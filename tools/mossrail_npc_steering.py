"""Deterministic cardinal steering for tile-based game NPCs."""
from collections import deque
from heapq import heappop, heappush
from itertools import count

DIRECTIONS = ((0, -1), (1, 0), (0, 1), (-1, 0))
MAX_CELLS = 65_536
COVER_STEPS = 8


def distance(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def line_of_sight(rows, start, end):
    """Tile-center Bresenham sight through static solid tiles only."""
    x, y = start
    tx, ty = end
    dx, dy = abs(tx - x), -abs(ty - y)
    sx, sy = (1 if x < tx else -1), (1 if y < ty else -1)
    error = dx + dy
    while (x, y) != (tx, ty):
        e2 = 2 * error
        if e2 >= dy:
            error += dy
            x += sx
        if e2 <= dx:
            error += dx
            y += sy
        if rows[y][x] == "#":
            return False
    return True


def advance(rows, at, intent, goal, occupied=(), threat=None):
    """Select one passable move from a validated map and intent."""
    start = tuple(at)
    goal = tuple(goal) if goal is not None else None
    threat = tuple(threat) if threat is not None else None
    width = len(rows[0]) if rows else 0
    height = len(rows)
    taken = {tuple(cell) for cell in occupied}
    taken.discard(start)

    def inside(cell):
        return 0 <= cell[0] < width and 0 <= cell[1] < height

    def walk(cell):
        return inside(cell) and rows[cell[1]][cell[0]] == "." and cell not in taken

    def neighbors(cell):
        x, y = cell
        for dx, dy in DIRECTIONS:
            nxt = (x + dx, y + dy)
            if walk(nxt):
                yield nxt

    def report(nxt, target, remaining, reason, blocked=False):
        return {"next": list(nxt), "target": list(target) if target is not None else None,
                "path_remaining": remaining, "reason": reason, "blocked": blocked}

    if (not width or width * height > MAX_CELLS or any(len(row) != width for row in rows)
            or not walk(start)):
        return report(start, goal, None, "invalid_start_or_grid", True)
    if intent == "rest":
        return report(start, start, 0, "rest")
    if intent in {"flee", "cover"} and (threat is None or not inside(threat)):
        return report(start, None, None, "missing_threat", True)
    if intent == "flee":
        options = list(neighbors(start))
        best = max(options, key=lambda pos: distance(pos, threat), default=start)
        if distance(best, threat) <= distance(start, threat):
            return report(start, None, None, "cannot_increase_distance", True)
        return report(best, best, 0, "flee")

    parent = {}

    def first_step(target, length, reason):
        step = target
        while step in parent and parent[step] != start:
            step = parent[step]
        return report(step, target, max(0, length - 1), reason)

    if intent == "cover":
        costs = {start: 0}
        pending = deque([start])
        while pending:
            pos = pending.popleft()
            length = costs[pos]
            if not line_of_sight(rows, threat, pos):
                return first_step(pos, length, "already_in_cover" if not length else "cover")
            if length < COVER_STEPS:
                for nxt in neighbors(pos):
                    if nxt not in costs:
                        costs[nxt], parent[nxt] = length + 1, pos
                        pending.append(nxt)
        return report(start, None, None, "no_reachable_cover", True)

    if intent not in {"chase", "search", "patrol", "form", "forage"}:
        return report(start, goal, None, "unknown_intent", True)
    if goal is None or not walk(goal):
        return report(start, goal, None, "blocked_target", True)
    if goal == start:
        return report(start, goal, 0, "arrived")
    costs = {start: 0}
    serial = count()
    queue = [(distance(start, goal), next(serial), 0, start)]
    while queue:
        _, _, cost, pos = heappop(queue)
        if costs[pos] != cost:
            continue
        if pos == goal:
            return first_step(pos, cost, "path")
        for nxt in neighbors(pos):
            length = cost + 1
            if length < costs.get(nxt, MAX_CELLS + 1):
                costs[nxt], parent[nxt] = length, pos
                heappush(queue, (length + distance(nxt, goal), next(serial), length, nxt))
    return report(start, goal, None, "unreachable_target", True)
