"""Exact single-impact swept particle collision for technical game VFX."""
from fractions import Fraction

from mossrail_access_policy import identifier
from mossrail_document import fail

MAX_VALUE = 1_000_000_000
MAX_BOXES = 128
PPM = 1_000_000


def require(ok, message):
    if not ok:
        fail("MR_VFX_COLLISION", message)


def integer(value, low=-MAX_VALUE, high=MAX_VALUE):
    return type(value) is int and low <= value <= high


def xyz(value):
    require(type(value) in (tuple, list) and len(value) == 3 and all(integer(x) for x in value),
            "Expected exactly three bounded integer particle coordinates.")
    return tuple(value)


def first_contact(origin, velocity, lo, hi):
    """Intersect with strict interior; tangent-only contacts do not reflect."""
    enter = leave = None
    hit_axis = None
    for axis, (pos, move, lower, upper) in enumerate(zip(origin, velocity, lo, hi)):
        if not move:
            if not lower < pos < upper:
                return None
            continue
        t0, t1 = Fraction(lower - pos, move), Fraction(upper - pos, move)
        near, far = min(t0, t1), max(t0, t1)
        if enter is None or near > enter:
            enter, hit_axis = near, axis
        if leave is None or far < leave:
            leave = far
        if enter is not None and leave is not None and enter >= leave:
            return None
    if enter is None or enter < 0 or enter > 1:
        return None
    return enter, hit_axis


def advance(pos, velocity, radius, boxes, bounce_ppm):
    """Advance to the first contact; remaining displacement is discarded.

    Radius expands each AABB by an axis-aligned padding. This is conservative
    near corners compared with a sphere. If the particle starts in that
    padded interior, freeze it there and emit an explicit overlap diagnostic.
    Reflections scale only the hit axis; tangent velocity is preserved.
    """
    origin, motion = xyz(pos), xyz(velocity)
    require(integer(radius, 0) and integer(bounce_ppm, 0, PPM)
            and type(boxes) in (list, tuple) and len(boxes) <= MAX_BOXES,
            "Invalid particle radius, restitution or box budget.")
    inside, hits, used = [], [], set()
    for box in boxes:
        require(type(box) is dict and box.keys() == {"id", "lo", "hi"} and identifier(box["id"])
                and box["id"] not in used, "Malformed or repeated particle obstacle.")
        used.add(box["id"])
        raw_lo, raw_hi = xyz(box["lo"]), xyz(box["hi"])
        require(all(a < b for a, b in zip(raw_lo, raw_hi)), "Particle collision boxes need positive extents.")
        lo, hi = tuple(x - radius for x in raw_lo), tuple(x + radius for x in raw_hi)
        if all(a < point < b for a, point, b in zip(lo, origin, hi)):
            inside.append(box["id"])
        elif (hit := first_contact(origin, motion, lo, hi)) is not None:
            hits.append((*hit, box["id"]))
    if inside:
        return list(origin), [0, 0, 0], [{"id": min(inside), "axis": None, "normal": [0, 0, 0],
                                         "time": [0, 1], "kind": "initial_overlap"}]
    if not hits:
        return [x + v for x, v in zip(origin, motion)], list(motion), []
    elapsed, axis, obstacle = min(hits)
    result = [x + int(elapsed * v) for x, v in zip(origin, motion)]
    reflected = list(motion)
    normal = [0, 0, 0]
    normal[axis] = -1 if motion[axis] > 0 else 1
    reflected[axis] = normal[axis] * (abs(motion[axis]) * bounce_ppm // PPM)
    return result, reflected, [{"id": obstacle, "axis": axis, "normal": normal,
                                "time": [elapsed.numerator, elapsed.denominator], "kind": "impact"}]
