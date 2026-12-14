"""Deterministic cardinal traversal for the Studio Grade tile-world plan."""

from mossrail_document import fail

DIRECTION = {"n": (0, -1), "e": (1, 0), "s": (0, 1), "w": (-1, 0)}
OPPOSITE = {"n": "s", "e": "w", "s": "n", "w": "e"}
BASE = {"at", "height", "walkable"}
OPTIONAL = {"ramp", "bridge_height", "door_open", "occluders"}


def _need(condition, message, **details):
    if not condition:
        fail("MR_STUDIO_TILE_WALK", message, **details)


def _integer(value):
    return type(value) is int and -1_000_000 <= value <= 1_000_000


def _coordinate(raw):
    _need(type(raw) is list and len(raw) == 2 and all(map(_integer, raw)),
          "Expected a bounded integer cell coordinate [x,y].")
    return tuple(raw)


def _cells(rows):
    _need(type(rows) is list and 1 <= len(rows) <= 16384, "Expected 1–16384 tile cells.")
    result = {}
    for row in rows:
        _need(type(row) is dict and BASE <= row.keys() <= BASE | OPTIONAL,
              "Tile cells require at, height and walkable; unknown fields are not supported.")
        at = _coordinate(row["at"])
        _need(at not in result, "Duplicate tile cell.", at=list(at))
        _need(_integer(row["height"]) and type(row["walkable"]) is bool,
              "Each tile cell must declare integer height and boolean walkable.", at=list(at))
        if "bridge_height" in row:
            _need(_integer(row["bridge_height"]) and row["bridge_height"] > row["height"]
                  and "ramp" not in row, "A bridge top must be above its base and cannot also be a ramp.",
                  at=list(at))
        if "ramp" in row:
            ramp = row["ramp"]
            _need(row["walkable"] and type(ramp) is dict and ramp.keys() == {"direction", "end_height"}
                  and type(ramp["direction"]) is str and ramp["direction"] in DIRECTION
                  and _integer(ramp["end_height"]) and ramp["end_height"] != row["height"],
                  "Expected a walkable directional ramp with distinct integer endpoints.", at=list(at))
        if "door_open" in row:
            _need(type(row["door_open"]) is bool and (row["walkable"] or "bridge_height" in row),
                  "A door must declare a boolean state on a traversable surface.", at=list(at))
        occluders = row.get("occluders", [])
        _need(type(occluders) is list and len(occluders) <= 16
              and all(type(name) is str and 1 <= len(name) <= 64 and name.isprintable() for name in occluders)
              and len(set(occluders)) == len(occluders),
              "Invalid bounded list of visual occluders.", at=list(at))
        result[at] = row
    return result


def _surface(cell):
    if "bridge_height" in cell:
        return "bridge"
    if "ramp" in cell:
        return "ramp"
    return "terrain"


def _height(cell):
    kind = _surface(cell)
    if kind == "bridge":
        return cell["bridge_height"]
    if kind == "ramp":
        total = cell["height"] + cell["ramp"]["end_height"]
        return total // 2 if total % 2 == 0 else total / 2
    return cell["height"]


def _edge(cell, direction):
    if "ramp" not in cell:
        return _height(cell)
    ramp = cell["ramp"]
    if direction == ramp["direction"]:
        return ramp["end_height"]
    if direction == OPPOSITE[ramp["direction"]]:
        return cell["height"]
    return None


def _standing(grid, at):
    cell = grid[at]
    return {"at": list(at), "height": _height(cell), "surface": _surface(cell),
            "occluders": list(cell.get("occluders", []))}


def walk(cells, start, steps):
    """Walk cardinally on exact shared edge heights, applying optional door events.

    Flat cells and bridge decks have a constant height. A ramp's reported
    standing height is at its center; only its axial edges permit passage.
    Visual occluders annotate the standing cell but never cause collisions.
    Door events change only the replay-local state, not the supplied cells.
    """
    grid = _cells(cells)
    current = _coordinate(start)
    doors = {at: cell["door_open"] for at, cell in grid.items() if "door_open" in cell}
    _need(current in grid and (grid[current]["walkable"] or "bridge_height" in grid[current])
          and doors.get(current, True), "Start must be on an open traversable surface.", at=list(current))
    _need(type(steps) is list and len(steps) <= 4096, "Expected at most 4096 walk or door steps.")
    trace = []
    initial = _standing(grid, current)
    blocked = traversed = 0
    for index, step in enumerate(steps):
        if type(step) is dict:
            _need(step.keys() == {"door", "open"} and type(step["open"]) is bool,
                  "Door steps require door coordinate and boolean open.", step=index)
            target = _coordinate(step["door"])
            _need(target in doors, "Door step references a cell without a door.", at=list(target), step=index)
            was_open = doors[target]
            result, reason = "door", "unchanged"
            if not step["open"] and current == target:
                result, reason = "door_blocked", "door_occupied"
            elif was_open != step["open"]:
                doors[target] = step["open"]
                reason = "opened" if step["open"] else "closed"
            trace.append({"step": index, "action": "door", "from": list(current), "to": list(target),
                          "result": result, "reason": reason, "door_open_before": was_open,
                          "door_open": doors[target], **_standing(grid, current)})
            continue
        _need(type(step) is str and step in DIRECTION,
              "Walk steps must be n/e/s/w or door events.", step=index)
        before = current
        dx, dy = DIRECTION[step]
        target = (before[0] + dx, before[1] + dy)
        next_cell = grid.get(target)
        in_height = _edge(grid[before], step)
        out_height = _edge(next_cell, OPPOSITE[step]) if next_cell else None
        if next_cell is None:
            reason = "missing_cell"
        elif not doors.get(target, True):
            reason = "closed_door"
        elif not (next_cell["walkable"] or "bridge_height" in next_cell):
            reason = "not_walkable"
        elif in_height is None or out_height is None:
            reason = "ramp_side"
        elif in_height != out_height:
            reason = "height_mismatch"
        else:
            reason = None
        if reason is None:
            current = target
            traversed += 1
        else:
            blocked += 1
        trace.append({"step": index, "action": step, "from": list(before), "to": list(target),
                      "result": "blocked" if reason is not None else "traversed", "reason": reason,
                      "edge_heights": {"from": in_height, "to": out_height}, **_standing(grid, current)})
    return {"start": initial, "final": _standing(grid, current), "trace": trace,
            "traversed": traversed, "blocked": blocked}
