"""Camera obstruction against bounded native-style solid 3D boxes."""
import math

from mossrail_document import fail

MAX_OBSTACLES = 256
MAX_COORDINATE = 1_000_000.0
SAFE_GAP = 1e-4


def require(ok, message):
    if not ok:
        fail("MR_CAMERA_GEOMETRY", message)


def number(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi


def point(value):
    require(type(value) in (tuple, list) and len(value) == 3
            and all(number(x, -MAX_COORDINATE, MAX_COORDINATE) for x in value),
            "Expected three finite bounded camera coordinates.")
    return tuple(float(x) for x in value)


def slab(origin, direction, lo, hi):
    enter, leave = 0.0, 1.0
    for start, step, floor, ceiling in zip(origin, direction, lo, hi):
        if step == 0:
            if not floor <= start <= ceiling:
                return None
            continue
        a, b = (floor - start) / step, (ceiling - start) / step
        if a > b:
            a, b = b, a
        enter, leave = max(enter, a), min(leave, b)
        if enter > leave:
            return None
    return enter


def clip_camera(target, eye, obstacles, radius):
    """Return the eye clipped to the first expanded-AABB contact.

    A conservative axis-aligned hull approximates the camera radius. The
    algorithm never pushes sideways or through an obstructing box. If the
    target is inside/touching an expanded solid, the reported eye collapses to
    the target (zero boom); callers can signal this unsolved obstruction.
    """
    origin, desired = point(target), point(eye)
    require(number(radius, 0, MAX_COORDINATE), "Camera radius must be finite and nonnegative.")
    require(type(obstacles) in (list, tuple) and len(obstacles) <= MAX_OBSTACLES,
            "Expected a bounded list of camera obstacles.")
    direction = tuple(b - a for a, b in zip(origin, desired))
    first = None
    ids = set()
    for obstacle in obstacles:
        require(type(obstacle) is dict and {"id", "min", "max"} <= obstacle.keys(),
                "Expected native-style AABB rows with an ID and bounds.")
        key, solid = obstacle["id"], obstacle.get("solid", True)
        require(type(key) is str and 0 < len(key) <= 96 and key not in ids
                and not any(ord(c) < 32 or ord(c) == 127 or 0xd800 <= ord(c) <= 0xdfff for c in key)
                and type(solid) is bool, "Invalid or repeated obstacle ID or solid flag.")
        ids.add(key)
        bounds = point(obstacle["min"]), point(obstacle["max"])
        require(all(a < b for a, b in zip(*bounds)), "Camera obstacles must have positive finite extents.")
        if not solid:
            continue
        lo, hi = tuple(x - radius for x in bounds[0]), tuple(x + radius for x in bounds[1])
        if (t := slab(origin, direction, lo, hi)) is not None:
            contact = (t, key)
            if first is None or contact < first:
                first = contact
    if first is None:
        return list(desired), None
    fraction, key = first
    length = math.hypot(*direction)
    if not fraction or not length:
        return list(origin), key
    fraction = max(0.0, fraction - SAFE_GAP / length)
    return [a + fraction * d for a, d in zip(origin, direction)], key
