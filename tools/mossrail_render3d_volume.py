"""Integrate homogeneous world-space volumes against an opaque HDR depth raster.

RGBA16F and OpenGL forward-Z depth are bottom-up. Input RGB is linear radiance;
alpha is blended independently. Scatter is a constant source radiance, not a
phase function or a light list. This is a CPU compositing pass.
"""
from math import exp, expm1, fsum, hypot, inf, isfinite
from struct import Struct
from mossrail_document import Fault

_RGBA = Struct("<4e")
_DEPTH = Struct("<f")
_MAX_HALF = 65504.0


def _check(valid, reason):
    if not valid:
        raise Fault("MR_RENDER3D_VOLUME", reason)


def _number(value, lower, upper):
    return type(value) in (int, float) and lower <= value <= upper and isfinite(value)


def _seq(values, size, lower, upper):
    return type(values) in (list, tuple) and len(values) == size and all(
        _number(x, lower, upper) for x in values)


def _inverse(camera):
    arr = [[float(camera[4 * c + r]) for c in range(4)] +
           [float(r == c) for c in range(4)] for r in range(4)]
    scales = [max(map(abs, row[:4])) for row in arr]
    _check(all(scales), "Camera matrix is singular.")
    for c in range(4):
        p = max(range(c, 4), key=lambda r: abs(arr[r][c]) / scales[r])
        _check(abs(arr[p][c]) > scales[p] * 1e-13, "Camera matrix is singular or ill-conditioned.")
        arr[c], arr[p] = arr[p], arr[c]
        scales[c], scales[p] = scales[p], scales[c]
        d = arr[c][c]
        arr[c] = [x / d for x in arr[c]]
        for r in range(4):
            if r != c:
                factor = arr[r][c]
                arr[r] = [x - factor * y for x, y in zip(arr[r], arr[c])]
    return [tuple(row[4:]) for row in arr]


def _position(matrix, x, y, z, *, infinity=False):
    pt = (x, y, z, 1)
    vec = [fsum(a * b for a, b in zip(row, pt)) for row in matrix]
    w = vec[3]
    if infinity and abs(w) < 1e-14:
        return None
    _check(w > 1e-14, "Camera unprojects part of the raster behind the eye.")
    xyz = tuple(v / w for v in vec[:3])
    _check(all(isfinite(v) for v in xyz), "Unprojected camera position is nonfinite.")
    return xyz


def _radius(a, b):
    return hypot(*(x - y for x, y in zip(a, b)))


def _intersect(origin, direction, lo, hi):
    begin, end = 0.0, inf
    for o, v, a, b in zip(origin, direction, lo, hi):
        if v == 0:
            if o < a or o > b:
                return None
            continue
        first, last = (a - o) / v, (b - o) / v
        begin = max(begin, min(first, last))
        end = min(end, max(first, last))
        if end <= begin:
            return None
    return begin, end


def _integrate(intervals):
    changes = {}
    for start, end, idx, density, tint in intervals:
        changes.setdefault(start, []).append((idx, (density, tint)))
        changes.setdefault(end, []).append((idx, None))
    live = {}
    energy = [0.0, 0.0, 0.0]
    transmission = 1.0
    prior = 0.0
    for point, updates in sorted(changes.items()):
        if live and point > prior:
            columns = tuple(live[i] for i in sorted(live))
            extinction = fsum(t[0] for t in columns)
            optical = (point - prior) * extinction
            absorption = -expm1(-optical)
            for ch in range(3):
                source = fsum(sigma * tint[ch] for sigma, tint in columns) / extinction
                energy[ch] += transmission * absorption * source
            transmission *= exp(-optical)
        for idx, term in updates:
            if term is None:
                del live[idx]
            else:
                live[idx] = term
        prior = point
    return transmission, energy


def compose(frame, camera, volumes):
    """Return (new frame, report). Depth accepts normalized float rows flattened,
    or exactly one little-endian float32 per texel. Never mutates input.
    """
    _check(type(frame) is dict and {"size", "rgba16f_le", "depth"} <= frame.keys(),
           "Expected RGBA16F frame with normalized opaque depth.")
    _check(frame.get("rows", "bottom-up") == "bottom-up", "Volume raster must use bottom-up rows.")
    size = frame["size"]
    _check(type(size) in (tuple, list) and len(size) == 2 and
           all(type(d) is int and 1 <= d <= 1024 for d in size), "Invalid volume raster size.")
    w, h = size
    n = w * h
    _check(type(volumes) in (tuple, list) and len(volumes) <= 32 and
           n * max(1, len(volumes)) <= 2_000_000, "Volume budget exceeded.")
    raw, depth = frame["rgba16f_le"], frame["depth"]
    _check(type(raw) is bytes and len(raw) == n * _RGBA.size, "Invalid RGBA16F payload.")
    if type(depth) is bytes:
        _check(len(depth) == n * _DEPTH.size, "Invalid packed depth payload.")
        depth = [value for value, in _DEPTH.iter_unpack(depth)]
    _check(_seq(depth, n, 0, 1), "Invalid forward-Z raster.")
    _check(_seq(camera, 16, -1e8, 1e8), "Invalid clip-from-world camera.")
    inverse = _inverse(camera)
    unique = set()
    for v in volumes:
        _check(type(v) is dict and v.keys() == {"id", "min", "max", "extinction", "scatter"}
               and type(v["id"]) is str and 1 <= len(v["id"]) <= 64 and
               v["id"].isascii() and v["id"].isprintable() and v["id"] not in unique
               and _seq(v["min"], 3, -1e8, 1e8) and _seq(v["max"], 3, -1e8, 1e8)
               and all(a < b for a, b in zip(v["min"], v["max"]))
               and _number(v["extinction"], 0, 1e6)
               and _seq(v["scatter"], 3, 0, _MAX_HALF), "Invalid homogeneous volume entry.")
        unique.add(v["id"])
    active = sorted((v for v in volumes if v["extinction"] > 0), key=lambda v: v["id"])
    result = bytearray(raw)
    touched = clipped = saturated = 0
    transmits = []
    for i, rgba in enumerate(_RGBA.iter_unpack(raw)):
        _check(all(isfinite(x) for x in rgba) and 0 <= rgba[3] <= 1, "Nonfinite HDR pixel or invalid alpha.")
        if not active:
            continue
        # The vector from near to mid works for orthographic/perspective and
        # also for infinite far projections without dividing by far w=0.
        sx = (2 * (i % w) + 1) / w - 1
        sy = (2 * (i // w) + 1) / h - 1
        near = _position(inverse, sx, sy, -1)
        mid = _position(inverse, sx, sy, 0)
        distance = _radius(near, mid)
        _check(distance > 1e-13, "Camera depth ray has zero length.")
        direction = tuple((b - a) / distance for a, b in zip(near, mid))
        at_depth = _position(inverse, sx, sy, 2 * depth[i] - 1, infinity=depth[i] == 1)
        far = inf if at_depth is None else _radius(near, at_depth)
        ends = []
        depth_limited = False
        for idx, v in enumerate(active):
            hit = _intersect(near, direction, v["min"], v["max"])
            if hit is None:
                continue
            a, b = hit
            if depth[i] < 1 and b > far:
                depth_limited = True
            if min(b, far) > a:
                ends.append((a, min(b, far), idx, v["extinction"], v["scatter"]))
        clipped += depth_limited
        if not ends:
            continue
        transmission, rgb = _integrate(ends)
        touched += 1
        transmits.append(transmission)
        channels = [rgba[ch] * transmission + rgb[ch] for ch in range(3)]
        saturated += any(abs(x) > _MAX_HALF for x in channels)
        channels = [max(-_MAX_HALF, min(_MAX_HALF, x)) for x in channels]
        _RGBA.pack_into(result, i * _RGBA.size, *channels, 1 - (1 - rgba[3]) * transmission)
    report = {"schema": "mossrail.render3d-volume/v1", "pixels": n, "volume_count": len(volumes),
              "affected_pixels": touched, "depth_limited_pixels": clipped, "saturated_pixels": saturated,
              "mean_affected_transmission": fsum(transmits) / touched if touched else None,
              "model": "homogeneous-beer-lambert-constant-source"}
    return {**frame, "rgba16f_le": bytes(result)}, report
