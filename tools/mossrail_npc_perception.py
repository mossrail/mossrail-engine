"""Deterministic fictional NPC perception against a native-aligned tile grid."""
import re

from mossrail_document import Fault

CODE = "MR_NPC_SIM_SCHEMA"
MAX_SIDE = 128
MAX_STIMULI = 128
MAX_MEMORY = 256
MAX_RANGE = 1024
MAX_TICK = 1_000_000_000
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
KINDS = ("threat", "ally", "neutral", "supply")
SENSES = ("vision", "hearing", "both")


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def ident(value):
    return type(value) is str and ID.fullmatch(value) is not None


def los(rows, start, target):
    """Mirror physics/aabb.cpp::visible, including its diagonal pinch rule.

    The destination cell itself may be solid (the blocker is visible); any
    intermediate solid cell, or two solid side cells at a diagonal, stop sight.
    """
    x, y = start
    tx, ty = target
    dx, dy = abs(tx-x), -abs(ty-y)
    sx, sy = (1 if x < tx else -1), (1 if y < ty else -1)
    error = dx + dy
    height, width = len(rows), len(rows[0])

    def solid(x, y):
        return not (0 <= x < width and 0 <= y < height) or rows[y][x] != "."

    while (x, y) != (tx, ty):
        twice = 2 * error
        old_x, old_y = x, y
        if twice >= dy:
            error += dy
            x += sx
        if twice <= dx:
            error += dx
            y += sy
        if x != old_x and y != old_y and solid(x, old_y) and solid(old_x, y):
            return False
        if (x, y) == (tx, ty):
            return True
        if solid(x, y):
            return False
    return True


def observe(rows, at, stimuli, memory, tick, *, vision, hearing, ttl, relations):
    """Return sensed stimuli and retained last-known positions without mutating input."""
    need(type(rows) is list and 1 <= len(rows) <= MAX_SIDE and type(rows[0]) is str
         and 1 <= len(rows[0]) <= MAX_SIDE, "Expected a bounded NPC tile grid.")
    width, height = len(rows[0]), len(rows)
    need(all(type(row) is str and len(row) == width and all(cell in ".#" for cell in row)
             for row in rows), "NPC tile rows must be rectangular and contain only '.' and '#'.")

    def point(value):
        return type(value) is list and len(value) == 2 and integer(value[0], 0, width-1) and integer(
            value[1], 0, height-1
        )

    need(point(at) and rows[at[1]][at[0]] == "." and integer(tick,0,MAX_TICK)
         and all(integer(value,0,MAX_RANGE) for value in (vision, hearing, ttl)),
         "Invalid observer position, tick or perception limits.")
    need(type(stimuli) is list and len(stimuli) <= MAX_STIMULI
         and type(memory) is dict and len(memory) <= MAX_MEMORY
         and type(relations) is dict and len(relations) <= MAX_MEMORY
         and all(ident(key) and integer(value,-100,100) for key, value in relations.items()),
         "Invalid stimulus, relation or memory inventory.")

    remembered = {}
    for key, row in memory.items():
        need(ident(key) and type(row) is dict and row.keys() == {"id", "at", "sense", "tick"}
             and row["id"] == key and point(row["at"]) and row["sense"] in SENSES
             and integer(row["tick"],0,tick), "Invalid last-known NPC observation.")
        if tick - row["tick"] <= ttl:
            remembered[key] = {**row, "at":list(row["at"])}

    visible, heard, seen, candidates = [], [], set(), []
    for row in stimuli:
        need(type(row) is dict and row.keys() == {"id", "at", "noise", "kind"}
             and ident(row["id"]) and row["id"] not in seen and point(row["at"])
             and integer(row["noise"],0,MAX_RANGE) and row["kind"] in KINDS,
             "Invalid or duplicated NPC stimulus.")
        key, location, noise, kind = (row[n] for n in ("id", "at", "noise", "kind"))
        seen.add(key)
        distance = abs(location[0]-at[0]) + abs(location[1]-at[1])
        sight = distance <= vision and los(rows, at, location)
        sound = noise > 0 and distance <= min(hearing, noise)
        if sight:
            visible.append(key)
        if sound:
            heard.append(key)
        if not (sight or sound):
            continue
        sensed = "both" if sight and sound else "vision" if sight else "hearing"
        remembered[key] = {"id":key, "at":list(location), "sense":sensed, "tick":tick}
        bias = relations.get(key, 0)
        hostile = kind == "threat" or bias < 0
        priority = 0 if hostile else {"supply":1,"neutral":2,"ally":3}[kind]
        rank = (priority, min(0,bias) if hostile else -bias, not sight, distance, key)
        candidates.append((rank, hostile, {**row, "at":list(location)}))

    # Bound persistence across multiple batches. Current observations outrank
    # older observations; ties use the same stable entity naming order.
    kept = sorted(remembered, key=lambda key: (-remembered[key]["tick"], key))[:MAX_MEMORY]
    candidates.sort(key=lambda entry: entry[0])
    return {"tick":tick, "visible":sorted(visible), "heard":sorted(heard),
            "target":candidates[0][2] if candidates else None,
            "threat":next((row for _, hostile, row in candidates if hostile), None),
            "memory":{key:remembered[key] for key in sorted(kept)}}
