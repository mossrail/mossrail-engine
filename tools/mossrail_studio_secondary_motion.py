"""Deterministic secondary-motion override for pinned Studio Grade chains."""

import math
import re

from mossrail_document import fail

_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_EPSILON = 1e-9
_CONSTRAINT_PASSES = 16
_SPEED_LIMIT = 20.0


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_SECONDARY_MOTION", message)


def _num(value, limit):
    return type(value) in (int, float) and -limit <= value <= limit


def _vector(raw, limit):
    return type(raw) in (list, tuple) and len(raw) == 3 and all(_num(x, limit) for x in raw)


def _add(a, b):
    return [x+y for x, y in zip(a,b)]


def _sub(a, b):
    return [x-y for x, y in zip(a,b)]


def _scale(a, value):
    return [x*value for x in a]


def _unit(a, fallback):
    length = math.hypot(*a)
    return _scale(a, 1/length) if length > _EPSILON else fallback


def _resolve_lengths(points, lengths, directions):
    for index, rest in enumerate(lengths):
        a, b = points[index:index+2]
        d = _sub(b, a)
        delta = _scale(_unit(d, directions[index]), math.hypot(*d)-rest)
        if index:
            points[index] = _add(a, _scale(delta, .5))
            points[index+1] = _sub(b, _scale(delta, .5))
        else:
            points[index+1] = _sub(b, delta)


def _resolve_spheres(points, spheres, collisions, initial_rest):
    for index in range(1, len(points)):  # fixed zero-mass pin
        for sphere in spheres:
            center, radius = sphere["center"], sphere["radius"]
            radial = _sub(points[index], center)
            if math.hypot(*radial) < radius - _EPSILON:
                radial = _unit(radial, initial_rest[index-1])
                points[index] = _add(center, _scale(radial, radius))
                collisions.add((index, sphere["id"]))


def _measure(points, lengths, spheres):
    errors = [abs(math.dist(a,b)-length) for a,b,length in zip(points, points[1:], lengths)]
    penetration = []
    for index, point in enumerate(points):
        for sphere in spheres:
            overlap = sphere["radius"] - math.dist(point, sphere["center"])
            if overlap > _EPSILON:
                penetration.append({"point": index, "sphere": sphere["id"], "depth": overlap})
    return max(errors, default=0.0), penetration


def simulate(anchors, offsets, *, fps=60, gravity=(0,-9.81,0), gusts=(),
             damping=0.12, spheres=(), static=False):
    """Return world-space chain points pinned to each measured anchor.

    Offsets are absolute rest point offsets from the first anchor, not
    per-link deltas. Point/sphere contacts are sampled each tick, not swept
    capsules or cloth. A fixed-pass position solver preserves the root pin
    and reports errors where length and collision constraints compete.
    Static fallback follows only the pin translation, measuring but not
    correcting its object intersections.
    """
    _need(type(anchors) is list and 1 <= len(anchors) <= 600 and all(_vector(x,10000) for x in anchors)
          and type(offsets) is list and 1 <= len(offsets) <= 16 and all(_vector(x,10) for x in offsets)
          and type(fps) is int and 15 <= fps <= 240 and _vector(gravity,100)
          and _num(damping,1) and damping >= 0 and type(static) is bool,
          "Expected bounded anchors, offsets, frame rate and motion parameters.")
    origin = [0,0,0]
    rest_shape = [origin, *offsets]
    deltas = [_sub(b,a) for a,b in zip(rest_shape, rest_shape[1:])]
    lengths = [math.hypot(*d) for d in deltas]
    _need(all(1e-4 <= length <= 5 for length in lengths), "Rest lengths must be 0.1 mm–5 m.")
    directions = [_scale(d, 1/length) for d,length in zip(deltas,lengths)]
    _need(type(gusts) in (tuple,list) and len(gusts) <= 32, "Invalid bounded gust track.")
    for row in gusts:
        _need(type(row) is dict and row.keys() == {"start","end","acceleration"}
              and type(row["start"]) is int and type(row["end"]) is int
              and 0 <= row["start"] < row["end"] <= len(anchors) and _vector(row["acceleration"],100),
              "Gusts need a valid half-open interval and finite acceleration.")
    _need(type(spheres) in (tuple,list) and len(spheres) <= 16, "Invalid bounded spheres.")
    sphere_ids = set()
    for row in spheres:
        _need(type(row) is dict and row.keys() == {"id","center","radius"}
              and type(row["id"]) is str and _NAME.fullmatch(row["id"]) and row["id"] not in sphere_ids
              and _vector(row["center"],10000) and _num(row["radius"],10) and row["radius"] >= 1e-4,
              "Invalid or duplicate collision sphere.")
        sphere_ids.add(row["id"])
    spheres = sorted(spheres, key=lambda row: row["id"])

    dt = 1/fps
    points = [_add(anchors[0], p) for p in rest_shape]
    previous = [p[:] for p in points]
    frames = []
    for tick, pin in enumerate(anchors):
        gust = [0.0,0.0,0.0]
        for row in gusts:
            if row["start"] <= tick < row["end"]:
                gust = _add(gust, row["acceleration"])
        acceleration = _add(gravity, gust)
        collisions = set()
        limited = False
        if static:
            points = [_add(pin,p) for p in rest_shape]
        else:
            next_points = [list(pin)]
            for point,last in zip(points[1:],previous[1:]):
                shift = _add(_scale(_sub(point,last), 1-damping), _scale(acceleration,dt*dt))
                distance = math.hypot(*shift)
                if distance > _SPEED_LIMIT*dt:
                    shift = _scale(shift,_SPEED_LIMIT*dt/distance)
                    limited = True
                next_points.append(_add(point,shift))
            previous, points = points, next_points
            for _ in range(_CONSTRAINT_PASSES):
                _resolve_lengths(points, lengths, directions)
                _resolve_spheres(points, spheres, collisions, directions)
        length_error, penetration = _measure(points, lengths, spheres)
        maximum_penetration = max((d["depth"] for d in penetration),default=0.0)
        unresolved = length_error > 0.001 or maximum_penetration > 0.001
        frames.append({"tick":tick, "points":points, "gust":gust,
                       "collisions":[{"point":i,"sphere":name} for i,name in sorted(collisions)],
                       "max_length_error":length_error, "penetration":penetration,
                       "max_penetration":maximum_penetration, "velocity_limited":limited,
                       "saturated":limited or unresolved})
    return {"mode":"static" if static else "dynamic", "rest_lengths":lengths, "frames":frames,
            "max_length_error":max(f["max_length_error"] for f in frames),
            "max_penetration":max(f["max_penetration"] for f in frames),
            "saturation_frames":sum(f["saturated"] for f in frames)}
