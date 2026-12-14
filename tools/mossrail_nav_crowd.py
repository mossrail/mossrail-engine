"""Deterministic disjoint node reservations for a bounded navmesh crowd."""
import re

from mossrail_document import Fault


CODE = "MR_NAV_CROWD"
MAX_AGENTS = 16
MAX_TICKS = 120
FIELDS = {"id", "start", "goal", "mode"}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
NODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
MODES = ("walk", "water", "air", "vehicle")


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def identifier(value, pattern=NAME):
    return type(value) is str and pattern.fullmatch(value) is not None


def path(router, source, goal, mode, blocked=()):
    result = router.route(source, goal, mode, extra_blocked=blocked)
    need(type(result) is dict and type(result.get("reachable")) is bool,
         "Crowd routing returned an invalid reachability receipt.")
    if not result["reachable"]:
        return None
    nodes = result.get("nodes")
    need(type(nodes) is list and len(nodes) >= 1 and nodes[0] == source and nodes[-1] == goal
         and all(identifier(value, NODE) for value in nodes),
         "Crowd routing returned an invalid node corridor.")
    return nodes


def simulate(router, agents, ticks):
    """Move at most one route edge per agent per tick, with explicit waiting.

    The deterministic priority is lexicographic agent ID. Occupied nodes are
    held until their occupants actually move earlier in the same tick. This
    permits following a departure but never sharing a node or reversing a
    reserved edge. It is a discrete policy, not a continuous avoidance solver
    or a completeness guarantee for all multi-agent paths.
    """
    need(type(ticks) is int and 0 <= ticks <= MAX_TICKS, "Expected 0–120 crowd ticks.")
    need(type(agents) is list and 1 <= len(agents) <= MAX_AGENTS,
         "Expected 1–16 agents sharing an active navmesh.")
    need(callable(getattr(router, "route", None)), "Expected a compatible navmesh router.")
    checked = {}
    claimed_starts = set()
    for raw in agents:
        need(type(raw) is dict and raw.keys() == FIELDS and identifier(raw["id"])
             and identifier(raw["start"], NODE) and identifier(raw["goal"], NODE)
             and raw["mode"] in MODES, "Invalid crowd agent declaration.")
        label, start = raw["id"], raw["start"]
        need(label not in checked and start not in claimed_starts,
             "Crowd agent IDs and starting nodes must be distinct.")
        claimed_starts.add(start)
        checked[label] = dict(raw)
    order = sorted(checked)
    positions = {label: checked[label]["start"] for label in order}
    waits = dict.fromkeys(order, 0)
    latest = dict.fromkeys(order, "waiting")
    static_cache = {}
    timeline = [{"tick": 0, "positions": dict(positions), "moves": [], "waiting": []}]

    def intrinsic(label):
        data = checked[label]
        key = positions[label], data["goal"], data["mode"]
        if key not in static_cache:
            local_route = path(router, *key)
            static_cache[key] = None if local_route is None else local_route[1:2]
        return static_cache[key]

    status = "tick_limit"
    for label in order:
        route = intrinsic(label)
        if route is None:
            latest[label] = "blocked"
        elif not route:
            latest[label] = "arrived"
    if all(latest[label] == "arrived" for label in order):
        status = "arrived"
    else:
        for tick in range(1, ticks + 1):
            occupied = set(positions.values())
            edges = set()
            moves, waiting = [], []
            for label in order:
                if latest[label] == "arrived":
                    continue
                current = positions[label]
                data = checked[label]
                static = intrinsic(label)
                if static is None:
                    wait_reason = "no_intrinsic_route"
                    latest[label] = "blocked"
                elif not static:
                    latest[label] = "arrived"
                    continue
                else:
                    candidate = static[0]
                    blocked = occupied - {current}
                    if candidate in blocked or (candidate, current) in edges:
                        dynamic = path(router, current, data["goal"], data["mode"], tuple(sorted(blocked)))
                        candidate = dynamic[1] if dynamic is not None and len(dynamic) > 1 else candidate
                    if candidate not in occupied and (candidate, current) not in edges:
                        occupied.remove(current)
                        occupied.add(candidate)
                        edges.add((current, candidate))
                        positions[label] = candidate
                        latest[label] = "arrived" if candidate == data["goal"] else "moved"
                        moves.append({"id": label, "from": current, "to": candidate})
                        continue
                    latest[label] = "waiting"
                    wait_reason = "occupied_or_reserved"
                waits[label] += 1
                waiting.append({"id": label, "reason": wait_reason})
            timeline.append({"tick": tick, "positions": dict(positions), "moves": moves, "waiting": waiting})
            if all(latest[label] == "arrived" for label in order):
                status = "arrived"
                break
            if not moves:
                status = "deadlock"
                break

    return {"status": status, "ticks_requested": ticks, "ticks_simulated": len(timeline) - 1,
            "priority": order, "agents": [
                {"id": label, "node": positions[label], "goal": checked[label]["goal"],
                 "mode": checked[label]["mode"], "status": latest[label], "wait_ticks": waits[label]}
                for label in order
            ], "timeline": timeline}
