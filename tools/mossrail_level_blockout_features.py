"""Validate authored cell-based feature metadata without running gameplay."""
import re

from mossrail_document import Fault


SCHEMA = "MR_BLOCKOUT_SCHEMA"
GEOMETRY = "MR_BLOCKOUT_GEOMETRY"
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
VOLUMES = ("trigger", "safe", "encounter", "secret", "checkpoint")
ACTORS = ("enemy", "resource")
FEATURES = {
    "goals": {"id", "at"}, "volumes": {"id", "kind", "rect"},
    "portals": {"id", "from", "to"}, "actors": {"id", "kind", "at"},
}
MAX_ENTRIES = 64


def need(condition, message, code=SCHEMA):
    if not condition:
        raise Fault(code, message)


def vector(raw, size, label):
    need(type(raw) is list and len(raw) == size and all(type(v) is int for v in raw),
         f"{label} must contain exactly {size} integer cell values.")
    return list(raw)


def validate(grid, raw):
    """Return validated, detached geometry and tags; never execute tags."""
    need(type(grid) is list and 1 <= len(grid) <= 128 and type(grid[0]) is str
         and 1 <= len(grid[0]) <= 128
         and all(type(row) is str and len(row) == len(grid[0]) and set(row) <= {".", "#"} for row in grid),
         "Expected a rectangular grid with 1–128 cells per side.")
    width, height = len(grid[0]), len(grid)
    need(type(raw) is dict and raw.keys() == {"spawn", *FEATURES},
         "Expected spawn, goals, volumes, portals and actors.")

    def walkable(raw_point, label):
        point = vector(raw_point, 2, label)
        x, y = point
        need(0 <= x < width and 0 <= y < height and grid[y][x] == ".",
             f"{label} must be within the grid on a walkable cell.", GEOMETRY)
        return point

    def volume(raw_rect):
        rect = vector(raw_rect, 4, "Volume rectangle")
        x, y, w, h = rect
        need(0 <= x < width and 0 <= y < height and 1 <= w <= width - x and 1 <= h <= height - y,
             "Volume dimensions must be positive and entirely within the grid.", GEOMETRY)
        need(any("." in row[x:x + w] for row in grid[y:y + h]),
             "Volume must intersect at least one walkable cell.", GEOMETRY)
        return rect

    checked = {"spawn": walkable(raw["spawn"], "Spawn")}
    known = set()
    for kind, keys in FEATURES.items():
        entries = raw[kind]
        need(type(entries) is list and len(entries) <= MAX_ENTRIES,
             f"Expected at most {MAX_ENTRIES} {kind}.")
        need(kind != "goals" or bool(entries), "Expected at least one walkable goal.")
        output = []
        for entry in entries:
            need(type(entry) is dict and entry.keys() == keys, f"Invalid feature fields in {kind}.")
            identifier = entry["id"]
            need(type(identifier) is str and ID.fullmatch(identifier) is not None and identifier not in known,
                 "Feature IDs must be bounded and unique across feature types.")
            known.add(identifier)
            row = {"id": identifier}
            if kind == "goals":
                row["at"] = walkable(entry["at"], "Goal")
            elif kind == "volumes":
                need(entry["kind"] in VOLUMES, "Unsupported volume kind.")
                row.update(kind=entry["kind"], rect=volume(entry["rect"]))
            elif kind == "portals":
                row["from"] = walkable(entry["from"], "Portal source")
                row["to"] = walkable(entry["to"], "Portal destination")
            else:
                need(entry["kind"] in ACTORS, "Unsupported actor kind.")
                row.update(kind=entry["kind"], at=walkable(entry["at"], "Actor"))
            output.append(row)
        checked[kind] = output
    return checked
