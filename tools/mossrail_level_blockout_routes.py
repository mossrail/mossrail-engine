"""Deterministic cardinal and directed-portal routes for a 2D blockout."""
from collections import defaultdict, deque

from mossrail_document import fail

MAX_CELLS = 65_536
CARDINAL = ((0, -1), (1, 0), (0, 1), (-1, 0))


def require(condition, message):
    if not condition:
        fail("MR_BLOCKOUT_GEOMETRY", message)


def analyze(grid, features, tile_clearance=1):
    """Report anchor-based BFS steps, routes and non-teleport distance."""
    width, height, tile = (grid[k] for k in ("width", "height", "tile_px"))
    rows = grid["rows"]
    require(type(tile_clearance) is int and 1 <= tile_clearance <= 3,
            "Tile clearance must be an integer width from 1 to 3.")
    require(all(type(v) is int and v >= 1 for v in (width, height, tile))
            and width * height <= MAX_CELLS and len(rows) == height
            and all(len(row) == width for row in rows),
            "Blockout grid is invalid or outside the route budget.")
    size = tile_clearance

    def passable(x, y):
        return (0 <= x <= width - size and 0 <= y <= height - size and
                all(rows[j][i] == "." for j in range(y, y + size) for i in range(x, x + size)))

    start = tuple(features["spawn"])
    require(passable(*start), "Spawn cannot fit the selected walkable footprint.")
    portals = defaultdict(list)
    for portal in sorted(features["portals"], key=lambda p: p["id"]):
        src, dst = tuple(portal["from"]), tuple(portal["to"])
        if passable(*src) and passable(*dst):
            portals[src].append((dst, portal["id"]))

    queue = deque([start])
    steps = {start: 0}
    parent = {}
    while queue:
        at = queue.popleft()
        x, y = at
        adjacent = [((x + dx, y + dy), None) for dx, dy in CARDINAL
                    if passable(x + dx, y + dy)]
        for nxt, portal in adjacent + portals[at]:
            if nxt not in steps:
                steps[nxt] = steps[at] + 1
                parent[nxt] = at, portal
                queue.append(nxt)

    goals = []
    for goal in features["goals"]:
        old = end = tuple(goal["at"])
        count = steps.get(end)
        result = {"id": goal["id"], "at": list(end), "reachable": count is not None,
                  "route": None, "steps": count, "distance_px": None, "portal_transitions": []}
        if count is not None:
            route = [list(end)]
            jumps = []
            while old != start:
                prev, portal = parent[old]
                if portal is not None:
                    jumps.append({"id": portal, "from": list(prev), "to": list(old), "step": steps[old]})
                old = prev
                route.append(list(old))
            result["route"] = list(reversed(route))
            result["portal_transitions"] = list(reversed(jumps))
            result["distance_px"] = (count - len(jumps)) * tile
        goals.append(result)

    return {"tile_clearance": tile_clearance, "goals": goals, "visited_cells": len(steps),
            "heatmap": [[steps.get((x, y)) for x in range(width)] for y in range(height)]}
