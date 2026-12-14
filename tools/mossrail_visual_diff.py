#!/usr/bin/env python3
"""Compare two project-local PNG snapshots without resampling or writing assets."""
import argparse
import hashlib
import io
import json
import sys
import warnings

from asset_inventory import InventoryError, project_root
from mossrail_art_check import MAX_FILE, MAX_PIXELS, read, require

SCHEMA = "mossrail.visual-diff/v1"
PPM = 1_000_000
CHANNELS = ("r", "g", "b", "a")


def integers(values, length, lo, hi):
    return (isinstance(values, (tuple, list)) and len(values) == length and
            all(type(v) is int and lo <= v <= hi for v in values))


def decode(root, path):
    try:
        from PIL import Image
    except ImportError as exc:
        raise InventoryError("MR_DIFF_PLATFORM", "Pillow is required for PNG comparison.") from exc
    require(isinstance(path, str) and path.lower().endswith(".png"),
            "MR_DIFF_FORMAT", "Expected a project-relative PNG name.", path)
    raw = read(root, path, MAX_FILE)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as head:
                w, h = head.size
                require(1 <= w <= 4096 and 1 <= h <= 4096 and w*h <= MAX_PIXELS,
                        "MR_DIFF_LIMIT", "PNG exceeds comparison pixel budget.", path)
                require(not head.is_animated, "MR_DIFF_FORMAT", "Use a static PNG snapshot.", path)
                head.verify()
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as img:
                rgba = img.convert("RGBA").tobytes()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise InventoryError("MR_DIFF_LIMIT", "PNG exceeds comparison pixel budget.", path) from exc
    except (OSError, SyntaxError, ValueError) as exc:
        raise InventoryError("MR_DIFF_FORMAT", "Invalid or unsupported PNG.", path) from exc
    return {"path": path, "size": [w, h], "sha256": hashlib.sha256(raw).hexdigest()}, rgba


def metrics(a, b, w, h, tolerances, alpha_mode):
    channel_peaks = [0, 0, 0, 0]
    channel_failures = [0, 0, 0, 0]
    different_pixels, over_pixels = 0, 0
    left, top, right, bottom = w, h, 0, 0
    witness = None
    for i in range(0, len(a), 4):
        ref, candidate = a[i:i+4], b[i:i+4]
        if ref == candidate:
            continue
        if alpha_mode == "visible" and ref[3] == candidate[3] == 0:
            continue
        different_pixels += 1
        above = False
        for ch, t in enumerate(tolerances):
            delta = abs(ref[ch] - candidate[ch])
            if delta > channel_peaks[ch]:
                channel_peaks[ch] = delta
            if delta > t:
                channel_failures[ch] += 1
                above = True
        if above:
            over_pixels += 1
            y, x = divmod(i // 4, w)
            left, top, right, bottom = min(left, x), min(top, y), max(right, x+1), max(bottom, y+1)
            if witness is None:
                witness = {"x": x, "y": y, "reference": list(ref), "candidate": list(candidate)}
    return {
        "pixels": w*h, "different_pixels": different_pixels, "over_tolerance_pixels": over_pixels,
        "over_tolerance_ppm_ceiling": (over_pixels * PPM + w*h - 1) // (w*h),
        "over_tolerance_bounds": [left, top, right, bottom] if over_pixels else None,
        "first_over_tolerance_pixel": witness,
        "max_abs_delta": dict(zip(CHANNELS, channel_peaks)),
        "over_tolerance_by_channel": dict(zip(CHANNELS, channel_failures)),
    }


def compare(root, reference, candidate, *, rgba_tolerance=(0, 0, 0, 0),
            max_pixels=0, max_ppm=0, expected_size=None, alpha_mode="straight"):
    """Return a versioned report; invalid inputs raise InventoryError."""
    require(integers(rgba_tolerance, 4, 0, 255) and
            type(max_pixels) is int and 0 <= max_pixels <= MAX_PIXELS and
            type(max_ppm) is int and 0 <= max_ppm <= PPM and
            (expected_size is None or integers(expected_size, 2, 1, 4096)) and
            alpha_mode in ("straight", "visible"),
            "MR_DIFF_POLICY", "Invalid dimensions, tolerance, pixel budget or alpha mode.")
    with project_root(root) as fd:
        ref, a = decode(fd, reference)
        cand, b = decode(fd, candidate)
    errors = []
    stats = None
    if expected_size is not None:
        for role, image in (("reference", ref), ("candidate", cand)):
            if image["size"] != list(expected_size):
                errors.append({"code": "MR_DIFF_RESOLUTION", "image": role,
                               "expected": list(expected_size), "actual": image["size"]})
    if ref["size"] != cand["size"]:
        errors.append({"code": "MR_DIFF_DIMENSIONS", "reference": ref["size"], "candidate": cand["size"]})
    else:
        stats = metrics(a, b, *ref["size"], rgba_tolerance, alpha_mode)
        count = stats["over_tolerance_pixels"]
        if count > max_pixels:
            errors.append({"code": "MR_DIFF_PIXEL_BUDGET", "maximum": max_pixels, "actual": count})
        if count * PPM > max_ppm * stats["pixels"]:
            errors.append({"code": "MR_DIFF_RATIO_BUDGET", "maximum_ppm": max_ppm,
                           "actual_ppm_ceiling": stats["over_tolerance_ppm_ceiling"]})
    return {"schema": SCHEMA, "ok": not errors, "reference": ref, "candidate": cand,
            "policy": {"rgba_tolerance": list(rgba_tolerance), "max_pixels": max_pixels,
                       "max_ppm": max_ppm, "alpha_mode": alpha_mode,
                       "expected_size": list(expected_size) if expected_size is not None else None},
            "metrics": stats, "diagnostics": errors}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True)
    p.add_argument("--reference", required=True, help="Project-relative baseline PNG.")
    p.add_argument("--candidate", required=True, help="Project-relative current PNG.")
    p.add_argument("--rgba-tolerance", type=int, nargs=4, default=(0, 0, 0, 0))
    p.add_argument("--max-pixels", type=int, default=0)
    p.add_argument("--max-ppm", type=int, default=0)
    p.add_argument("--expected-size", type=int, nargs=2)
    p.add_argument("--alpha-mode", choices=("straight", "visible"), default="straight")
    args = p.parse_args(argv)
    try:
        result = compare(**vars(args))
    except InventoryError as exc:
        result = {"schema": SCHEMA, "ok": False, "diagnostics": [
            {"code": exc.code, "message": str(exc), "path": exc.path}]}
        print(json.dumps(result, sort_keys=True, ensure_ascii=True))
        return 2
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
