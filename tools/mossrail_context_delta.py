#!/usr/bin/env python3
"""Read-only compact scene summaries and revision-bound context deltas."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

from mossrail_document import Fault, Workspace, encode, fail, graph, require_rev, revision, sha
from mossrail_scene_audit import journal_rows, projection, verified_snapshot

SCHEMA = "mossrail.scene-agent-context/v1"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FIELDS = ("id", "parent", "local")
FIELDS = ("id", "parent", "local", "world", "collider2d", "collider2d_world",
          "sprite_digest", "track_digest", "other_digest")
MAX_BYTES = 96 * 1024
MAX_ROWS = 32768
CURSOR = re.compile(r"v1\.([a-f0-9]{32})\.([1-9][0-9]{0,4})\Z")
UID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def validate_query(contains, limit, depth=None):
    if not (type(contains) is str and len(contains) <= 128 and
            not any(ord(c) < 32 or 0xd800 <= ord(c) <= 0xdfff for c in contains) and
            type(limit) is int and 1 <= limit <= 60):
        fail("MR_CONTEXT_ARGUMENT", "Expected a filter of at most 128 characters and page limit 1–60.")
    if depth is not None and (type(depth) is not int or not 0 <= depth <= 8):
        fail("MR_CONTEXT_ARGUMENT", "Summary page depth must be 0–8.")


def identity(doc):
    identifiers = {}
    used = set()
    for node in doc["nodes"]:
        name = node["id"]
        if "agent_uid" in node:
            uid = node["agent_uid"]
            if not isinstance(uid, str) or UID.fullmatch(uid) is None:
                fail("MR_CONTEXT_ID", "agent_uid must be an opaque 1–64 character ASCII identifier.", id=name)
            stable = "uid:" + uid
        else:
            stable = "id:" + name
        if stable in used:
            fail("MR_CONTEXT_ID", "Duplicate stable agent identity.", stable_id=stable)
        used.add(stable)
        identifiers[name] = stable
    return identifiers


def page(query, rows, cursor):
    limit = query["limit"]
    fingerprint = sha(encode(query))[:32]
    offset = 0
    if cursor is not None:
        match = CURSOR.fullmatch(cursor) if type(cursor) is str else None
        if match is None or match[1] != fingerprint or not 0 < int(match[2]) <= MAX_ROWS:
            fail("MR_CONTEXT_CURSOR", "Cursor is not for this revision, scene, selection or projection.")
        offset = int(match[2])
        if offset >= len(rows) or offset % limit:
            fail("MR_CONTEXT_CURSOR", "Cursor does not address an available page.")
    after = offset + limit
    return {"total": len(rows), "rows": rows[offset:after], "offset": offset,
            "next_cursor": f"v1.{fingerprint}.{after}" if after < len(rows) else None}


def hierarchy(doc, world):
    key = identity(doc)
    visual = doc.get("visual", {})
    sprites = visual.get("sprites", {})
    motion = visual.get("motion", {}).get("tracks", {})
    nodeinfo = {}
    children = {None: []}
    for row in world:
        name = row["id"]
        children[name] = []
        nodeinfo[name] = {"id": name, "stable_id": key[name], "parent": row["parent"],
                          "subtree": {"nodes": 1, "sprites": int(name in sprites), "tracks": int(name in motion),
                                      "colliders": int("collider2d_world" in row), "height": 0}}
    for name, row in nodeinfo.items():
        children[row["parent"]].append(name)
    for group in children.values():
        group.sort(key=key.__getitem__)
    ordered = []
    pending = [(name, 0) for name in reversed(children[None])]
    while pending:
        name, depth = pending.pop()
        nodeinfo[name]["depth"] = depth
        ordered.append(name)
        pending.extend((child, depth + 1) for child in reversed(children[name]))
    for name in reversed(ordered):
        item = nodeinfo[name]
        subs = item["subtree"]
        item["children"] = len(children[name])
        if item["parent"] is not None:
            parent = nodeinfo[item["parent"]]["subtree"]
            for field in ("nodes", "sprites", "tracks", "colliders"):
                parent[field] += subs[field]
            parent["height"] = max(parent["height"], 1 + subs["height"])
    return nodeinfo, children


def summary(workspace, path, expected_revision, *, parent=None, depth=0, contains="", limit=16, cursor=None):
    validate_query(contains, limit, depth)
    expected_revision = revision(expected_revision)
    raw = workspace.read(path)[0]
    require_rev(expected_revision, sha(raw))
    doc, world = graph(workspace.engine, raw)
    details, child_lists = hierarchy(doc, world)
    if parent not in child_lists:
        fail("MR_CONTEXT_PARENT", "Parent not found by exact scene node ID.", id=parent)
    selection = contains.casefold()
    stack = [(name, 0) for name in reversed(child_lists[parent])]
    rows = []
    while stack:
        name, distance = stack.pop()
        record = details[name]
        if not selection or selection in name.casefold():
            rows.append(record)
        if distance < depth:
            stack.extend((child, distance+1) for child in reversed(child_lists[name]))
    counts = {key: 0 for key in ("nodes", "sprites", "tracks", "colliders")}
    counts["height"] = None
    for child in child_lists[parent]:
        for key in ("nodes", "sprites", "tracks", "colliders"):
            counts[key] += details[child]["subtree"][key]
        prior = -1 if counts["height"] is None else counts["height"]
        counts["height"] = max(prior, details[child]["subtree"]["height"])
    bound = {"schema": SCHEMA, "op": "summary", "path": path, "revision": expected_revision,
             "parent": parent, "depth": depth, "contains": selection, "limit": limit}
    report = {"schema": SCHEMA, "op": "summary", "path": path, "revision": expected_revision,
              "scope": {"parent": parent, "depth": depth, "contains": contains, "descendants": counts},
              **page(bound, rows, cursor)}
    require_rev(expected_revision, sha(workspace.read(path)[0]))
    return checked(report)


def load_base(workspace, path, base, tip, head):
    if base == tip:
        return head, None
    try:
        with workspace.read_journal(path) as journal:
            if "pending.json" in os.listdir(journal):
                fail("MR_JOURNAL_PENDING", "A pending journal must be repaired by an authorized writer.")
            receipts, _, _ = journal_rows(journal, path, False)
            record = next((line for line in reversed(receipts) if line["before"] == base), None)
            if record is None:
                fail("MR_REVISION_NOT_RETAINED", "Base revision is not retained in this scene journal.")
            return verified_snapshot(journal, record), receipts[-1]["after"] == tip
    except FileNotFoundError:
        fail("MR_REVISION_NOT_RETAINED", "Base revision is not retained in this scene journal.")


def keyed(doc, world):
    keys = identity(doc)
    rows, settings = projection(doc, world)
    result = {}
    for name, row in rows.items():
        parent = row["parent"]
        result[keys[name]] = {**row, "id": name, "parent": keys[parent] if parent is not None else None}
    return result, settings


def delta(workspace, path, base_revision, expected_revision, *, kind=None, fields=None, contains="", limit=16,
          cursor=None):
    validate_query(contains, limit)
    expected_revision, base_revision = revision(expected_revision), revision(base_revision)
    fields = list(DEFAULT_FIELDS) if fields is None else fields
    if (kind not in (None, "added", "removed", "changed") or type(fields) not in (list,tuple)
            or not fields or any(f not in FIELDS for f in fields) or len(set(fields)) != len(fields)):
        fail("MR_CONTEXT_ARGUMENT", "Unknown or repeated delta filters or projection fields.")
    head = workspace.read(path)[0]
    require_rev(expected_revision, sha(head))
    base, journal_tip = load_base(workspace, path, base_revision, expected_revision, head)
    before, original_settings = keyed(*graph(workspace.engine, base))
    if base == head:
        after, new_settings = before, original_settings
    else:
        after, new_settings = keyed(*graph(workspace.engine, head))
    totals = Counter({"added": 0, "removed": 0, "changed": 0})
    rows = []
    selection = contains.casefold()
    for stable in sorted(before.keys() | after.keys()):
        old, current = before.get(stable), after.get(stable)
        if old is None:
            tag, changed_fields = "added", list(FIELDS)
        elif current is None:
            tag, changed_fields = "removed", list(FIELDS)
        else:
            tag = "changed"
            changed_fields = [key for key in FIELDS if old[key] != current[key]]
            if not changed_fields:
                continue
        totals[tag] += 1
        if kind is not None and kind != tag:
            continue
        labels = [row["id"] for row in (old, current) if row is not None]
        if selection and not any(selection in name.casefold() for name in labels):
            continue
        details = {}
        for key in fields:
            if key not in changed_fields:
                continue
            details[key] = {}
            if old is not None:
                details[key]["before"] = old[key]
            if current is not None:
                details[key]["after"] = current[key]
        rows.append({"stable_id": stable, "id": labels[-1], "kind": tag,
                     "changed_fields": changed_fields, "fields": details})
    bound = {"schema": SCHEMA, "op": "delta", "path": path, "base_revision": base_revision,
             "revision": expected_revision, "kind": kind, "contains": selection, "fields": list(fields), "limit": limit}
    report = {"schema": SCHEMA, "op": "delta", "path": path, "base_revision": base_revision,
              "revision": expected_revision, "journal_tip_matches": journal_tip, "counts": dict(totals),
              "settings_changed": [key for key in original_settings if original_settings[key] != new_settings[key]],
              **page(bound, rows, cursor)}
    require_rev(expected_revision, sha(workspace.read(path)[0]))
    return checked(report)


def checked(report):
    if len(encode(report)) > MAX_BYTES:
        fail("MR_CONTEXT_LIMIT", "Context output exceeds 96 KiB; narrow the projection or page size.")
    return report


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, default=Path("."))
    cli.add_argument("--engine", type=Path, default=ROOT/"build/engine")
    sub = cli.add_subparsers(dest="operation", required=True)
    for op in ("summary", "delta"):
        parser = sub.add_parser(op)
        parser.add_argument("path")
        parser.add_argument("--expected-revision", required=True)
        parser.add_argument("--contains", default="")
        parser.add_argument("--limit", type=int, default=16)
        parser.add_argument("--cursor")
        if op == "summary":
            parser.add_argument("--parent")
            parser.add_argument("--depth", type=int, default=0)
        else:
            parser.add_argument("--base-revision", required=True)
            parser.add_argument("--kind", choices=("added", "removed", "changed"))
            parser.add_argument("--fields", help="Comma-separated selective fields")
    args = vars(cli.parse_args(argv))
    work, engine, op = (args.pop(key) for key in ("workspace", "engine", "operation"))
    if args.get("fields") is not None:
        args["fields"] = args["fields"].split(",")
    try:
        with Workspace(work, engine, read_only=True) as workspace:
            result = (summary if op == "summary" else delta)(workspace, **args)
        sys.stdout.buffer.write(encode(result))
        return 0
    except Fault as error:
        info = error.data
    except (OSError, ValueError, UnicodeError, RecursionError) as error:
        info = {"code": "MR_CONTEXT_IO", "severity": "error", "message": str(error)[:240]}
    print(json.dumps({"ok": False, "diagnostics": [info]}, ensure_ascii=True), file=sys.stderr)
    return 3 if info["code"] in ("MR_CONFLICT", "MR_BUSY") else 2


if __name__ == "__main__":
    raise SystemExit(main())
