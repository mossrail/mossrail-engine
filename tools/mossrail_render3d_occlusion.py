"""Conservative same-frame max-depth HZB over a real opaque forward-Z depth raster.

Matrices are column-major OpenGL clip transforms, and depth is row-major with
origin at lower left, normalized near=0/far=1/clear=1. The host must supply
opaque occluder-only depth and authoritative frame/camera identity. Do not
feed approximate bounds coverage, screen colors, or previous-frame reprojection.
"""
from math import ceil, floor, isfinite, prod
from itertools import product
from mossrail_document import Fault
from mossrail_render3d_graph import Pass, compile_schedule, execute

_PASSES = (
    Pass("hzb_max_reduce", (("opaque_depth", "texture"),), (("hzb", "ordered"),)),
    Pass("conservative_select", (("hzb", "texture"),), (("selection", "ordered"),)),
)


def _need(ok, reason):
    if not ok:
        raise Fault("MR_RENDER3D_OCCLUSION", reason)


def _number(x, scale):
    return type(x) in (float, int) and -scale <= x <= scale and isfinite(x)


def _values(xs, count, scale):
    return type(xs) in (list, tuple) and len(xs) == count and all(_number(x, scale) for x in xs)


def _pyramid(depth, width, height):
    levels = [(width, height, depth)]
    while width != 1 or height != 1:
        nxt_w, nxt_h = (width + 1) // 2, (height + 1) // 2
        reduced = []
        for yy in range(nxt_h):
            for xx in range(nxt_w):
                reduced.append(max(depth[y * width + x]
                    for y in range(yy * 2, min(yy * 2 + 2, height))
                    for x in range(xx * 2, min(xx * 2 + 2, width))))
        width, height, depth = nxt_w, nxt_h, reduced
        levels.append((width, height, depth))
    return levels


def _project(box, camera, width, height, epsilon):
    lo, hi = box["min"], box["max"]
    points = []
    for xyz in product(*zip(lo, hi)):
        q = (*xyz, 1)
        x, y, z, w = (sum(camera[4 * c + r] * q[c] for c in range(4)) for r in range(4))
        # Near-plane/behind-eye intersections invalidate an unclipped corner
        # rectangle. Keep the whole candidate rather than attempting to occlude.
        slack = max(1e-10, epsilon) * max(1, abs(z), abs(w))
        if w <= slack or z + w <= slack:
            return "near-or-eye", None
        points.append((x / w, y / w, z / w))
    pixels = [((x + 1) * width / 2, (y + 1) * height / 2) for x, y, _ in points]
    left = min(p[0] for p in pixels)
    right = max(p[0] for p in pixels)
    low = min(p[1] for p in pixels)
    high = max(p[1] for p in pixels)
    if right < 0 or left > width or high < 0 or low > height:
        # A separate frustum pass, not this HZB, decides what to do.
        return "outside-viewport", None
    rect = (max(0, floor(left) - 1), max(0, floor(low) - 1),
            min(width, ceil(right) + 1), min(height, ceil(high) + 1))
    nearest = min((z + 1) / 2 for _, _, z in points)
    if nearest >= 1 or rect[0] >= rect[2] or rect[1] >= rect[3]:
        return "outside-depth-or-empty", None
    return None, (rect, nearest)


def _witness(levels, rect):
    a, b, c, d = rect
    # At most three covering cells per axis, using a superset of the
    # rectangle. Any clear/too-far texel in that superset keeps the object.
    lod = min(len(levels) - 1, max(c - a, d - b).bit_length() - 1)
    span = 1 << lod
    width, _, depths = levels[lod]
    farthest = max(depths[y * width + x]
        for y in range(b // span, (d - 1) // span + 1)
        for x in range(a // span, (c - 1) // span + 1))
    return lod, farthest


def select(depth, width, height, camera, boxes, *, depth_camera, depth_frame, frame, epsilon=1e-5):
    _need(type(width) is int and type(height) is int and 1 <= width <= 1024
          and 1 <= height <= 1024, "Unsupported depth raster dimensions.")
    _need(type(frame) is int and type(depth_frame) is int and
          0 <= frame <= (1 << 53) - 1 and 0 <= depth_frame <= (1 << 53) - 1,
          "Frames require exact nonnegative identities.")
    _need(_values(camera, 16, 1e6) and _values(depth_camera, 16, 1e6) and
          _number(epsilon, 0.01) and epsilon > 0, "Invalid camera matrix or tolerance.")
    _need(type(boxes) in (list, tuple) and len(boxes) <= 4096, "Invalid candidate sequence.")
    known = set()
    for box in boxes:
        _need(type(box) is dict and box.keys() == {"id", "min", "max"}
              and type(box["id"]) is str and 1 <= len(box["id"]) <= 80 and box["id"].isascii()
              and box["id"].isprintable() and box["id"] not in known
              and _values(box["min"], 3, 1e9) and _values(box["max"], 3, 1e9)
              and all(a <= b for a, b in zip(box["min"], box["max"])), "Invalid candidate bounds or ID.")
        known.add(box["id"])
    _need(_values(depth, prod((width, height)), 1) and all(z >= 0 for z in depth),
          "Expected one finite, normalized, forward-Z depth per pixel.")
    report = {"schema": "mossrail.render3d-occlusion/v1", "visible": [], "occluded": [],
              "decisions": [], "levels": [], "passes": [], "frame": frame,
              "depth_frame": depth_frame, "conservative": True}
    if frame != depth_frame or tuple(camera) != tuple(depth_camera):
        for row in boxes:
            report["visible"].append(row["id"])
            report["decisions"].append({"id": row["id"], "reason": "stale-depth-or-camera"})
        return report

    levels = []

    def reduce():
        levels.extend(_pyramid(tuple(depth), width, height))
        report["levels"] = [[w, h] for w, h, _ in levels]
        report["passes"].append("hzb_max_reduce")

    def test():
        report["passes"].append("conservative_select")
        for box in boxes:
            key = box["id"]
            reason, projected = _project(box, camera, width, height, epsilon)
            item = {"id": key}
            occluded = False
            if projected is not None:
                rect, nearest = projected
                lod, farthest = _witness(levels, rect)
                # Strict gap, with positive tolerance for finite precision and
                # no claim on coplanar, touching, or clear samples.
                occluded = farthest + epsilon < nearest
                reason = "strict-depth-gap" if occluded else "insufficient-coverage-or-gap"
                item.update(rect=list(rect), level=lod, farthest=farthest, nearest=nearest)
            item["reason"] = reason
            report["decisions"].append(item)
            report["occluded" if occluded else "visible"].append(key)

    schedule = compile_schedule(_PASSES, ("opaque_depth",), ("selection",))
    execute(schedule, {"hzb_max_reduce": reduce, "conservative_select": test}, lambda mask: None)
    return report
