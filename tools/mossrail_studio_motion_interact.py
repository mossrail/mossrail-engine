"""Deterministic Studio Grade prop interaction from measured native joint transforms."""

import math
import re
from itertools import product

from mossrail_document import fail

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
EPSILON = 1e-9
AXES = tuple(product((-1, 1), repeat=3))


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_MOTION_INTERACT", message)


def _vector(raw, size):
    return type(raw) in (tuple, list) and len(raw) == size and all(
        type(x) in (int, float) and -10000 <= x <= 10000 for x in raw)


def _cross(a, b):
    return [a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0]]


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _transform(columns, xyz):
    return [sum(columns[j][i]*xyz[j] for j in range(3)) for i in range(3)]


def _plus(a, b):
    return [x + y for x, y in zip(a, b)]


def _minus(a, b):
    return [x - y for x, y in zip(a, b)]


def _inverse(columns, xyz, determinant=None):
    a, b, c = columns
    rows = [_cross(b, c), _cross(c, a), _cross(a, b)]
    det = _dot(a, rows[0]) if determinant is None else determinant
    _need(abs(det) >= EPSILON, "The hand socket transform must be invertible.")
    return [_dot(row, xyz)/det for row in rows]


def _pose(matrix):
    _need(_vector(matrix, 16) and [matrix[i] for i in (3, 7, 11, 15)] == [0, 0, 0, 1],
          "The native hand witness must be a flat column-major affine matrix.")
    columns = [list(matrix[i:i+3]) for i in (0, 4, 8)]
    _need(abs(_dot(columns[0], _cross(*columns[1:]))) >= EPSILON, "The hand socket has singular axes.")
    return columns, list(matrix[12:15])


def _obstacles(rows):
    _need(type(rows) in (tuple, list) and len(rows) <= 128, "Invalid collider list.")
    seen = set()
    for row in rows:
        _need(type(row) is dict and row.keys() == {"id", "lo", "hi"}
              and type(row["id"]) is str and NAME.fullmatch(row["id"]) and row["id"] not in seen
              and row["id"] != "floor" and _vector(row["lo"], 3) and _vector(row["hi"], 3)
              and all(a < b for a, b in zip(row["lo"], row["hi"])), "Invalid closure/collider bounds.")
        seen.add(row["id"])
    return sorted(rows, key=lambda row: row["id"])


def _bounds(axes, center, half_extent):
    corners = [_plus(center, _transform(axes, [sign * h for sign, h in zip(signs, half_extent)]))
               for signs in AXES]
    return {"lo": [min(col) for col in zip(*corners)], "hi": [max(col) for col in zip(*corners)]}


def _hits(a, obstacles, floor):
    hits = []
    if a["lo"][1] < floor - EPSILON:
        hits.append({"id": "floor", "depth": floor - a["lo"][1]})
    for b in obstacles:
        if all(min(x, y) - max(u, v) > EPSILON
               for x, y, u, v in zip(a["hi"], b["hi"], a["lo"], b["lo"])):
            depth = min(min(x - v, y - u)
                        for x, y, u, v in zip(a["hi"], b["hi"], a["lo"], b["lo"]))
            hits.append({"id": b["id"], "depth": depth})
    return hits


def interact(frames, prop, phases, *, hand, floor_y=0, colliders=(), tolerance=0.05):
    """Attach at contact only in socket range; follow and release without snapping.

    World axes are Y-up. Collider checks are conservative affine-prop AABBs;
    travel uses the union of previous and proposed cell-space AABBs. A blocked
    proposal leaves the last safe transform in place and fails the proof.
    """
    _need(type(hand) is str and NAME.fullmatch(hand) and type(floor_y) in (int, float)
          and -10000 <= floor_y <= 10000 and type(tolerance) in (int, float)
          and 0 < tolerance <= 0.5, "Invalid hand socket, floor or contact tolerance.")
    _need(type(prop) is dict and prop.keys() == {"position", "socket", "half_extent"}
          and all(_vector(prop[k], 3) for k in prop)
          and all(0 < h <= 100 for h in prop["half_extent"])
          and all(abs(s) <= h for s, h in zip(prop["socket"], prop["half_extent"])),
          "Prop must provide a local socket inside positive half-extents.")
    obstacles = _obstacles(colliders)
    _need(type(frames) is list and 1 <= len(frames) <= 600, "Expected 1–600 native frame witnesses.")
    key_order = ("anticipation", "contact", "release", "recovery_end")
    _need(type(phases) is dict and phases.keys() == set(key_order)
          and all(type(phases[key]) is int and 0 <= phases[key] < len(frames) for key in key_order)
          and all(phases[a] < phases[b] for a, b in zip(key_order, key_order[1:])),
          "Interaction phases must be ordered within the available native ticks.")
    poses = []
    for tick, frame in enumerate(frames):
        _need(type(frame) is dict and type(frame.get("tick")) is int and frame["tick"] == tick
              and type(frame.get("world")) is dict and hand in frame["world"],
              "Expected contiguous native frame witnesses with the selected hand joint.")
        poses.append(_pose(frame["world"][hand]))

    center = list(prop["position"])
    axes = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    extent = prop["half_extent"]
    attached_tick = released_tick = None
    active = False
    local_center = relative_axes = None
    result = []
    for tick, (hand_axes, hand_position) in enumerate(poses):
        phase = "idle"
        if phases["anticipation"] <= tick < phases["contact"]:
            phase = "anticipation"
        elif phases["contact"] <= tick < phases["release"]:
            phase = "contact"
        elif phases["release"] <= tick <= phases["recovery_end"]:
            phase = "recovery"

        socket_before = _plus(center, _transform(axes, prop["socket"]))
        distance = math.dist(hand_position, socket_before)
        bounds = _bounds(axes, center, extent)
        hits = _hits(bounds, obstacles, floor_y)
        blocked = []
        decision = "hold"
        if tick == phases["contact"]:
            if hits:
                decision = "initial_penetration"
            elif distance > tolerance:
                decision = "out_of_reach"
            else:
                local_center = _inverse(hand_axes, _minus(center, hand_position))
                relative_axes = [_inverse(hand_axes, col) for col in axes]
                active, attached_tick, decision = True, tick, "attach"
        elif tick == phases["release"] and active:
            active, released_tick, decision = False, tick, "release"
        elif active:
            candidate_center = _plus(hand_position, _transform(hand_axes, local_center))
            candidate_axes = [_transform(hand_axes, col) for col in relative_axes]
            candidate = _bounds(candidate_axes, candidate_center, extent)
            swept = {"lo": [min(a, b) for a, b in zip(bounds["lo"], candidate["lo"])],
                     "hi": [max(a, b) for a, b in zip(bounds["hi"], candidate["hi"])]}
            blocked = _hits(swept, obstacles, floor_y)
            if blocked:
                decision = "blocked"
            else:
                axes, center, bounds, decision = candidate_axes, candidate_center, candidate, "follow"
                hits = _hits(bounds, obstacles, floor_y)

        socket = _plus(center, _transform(axes, prop["socket"]))
        # A blocked object retains its last safe world transform; report both
        # attempted and actual clearance separately.
        result.append({"tick": tick, "phase": phase, "hand": hand_position, "socket": socket,
                       "position": center, "axes": axes, "bounds": bounds, "attached": active,
                       "penetration": hits, "blocked_by": blocked, "decision": decision,
                       "distance": math.dist(hand_position, socket), "contact_distance": distance})
    return {"frames": result, "attached_tick": attached_tick, "released_tick": released_tick,
            "passed": attached_tick is not None and released_tick is not None
                      and all(not row["penetration"] and not row["blocked_by"] for row in result)}
