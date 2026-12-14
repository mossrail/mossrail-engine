#!/usr/bin/env python3
"""Offline art policy gate for existing PNG files and Mossrail scene sprites."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
import re
import sys

from asset_inventory import (
    InventoryError, ORIGINS, descend, file_fd, plain_text, project_root, relparts,
)

SCHEMA = "mossrail.art-check/v1"
MAX_FILE = 16 * 1024**2
MAX_PIXELS = 1024**2 * 4
MAX_ASSETS = 128
MAX_BYTES_TOTAL = 64 * 1024**2
MAX_PIXELS_TOTAL = 16 * 1024**2
PREFIX = "data:image/png;base64,"


class ArtError(InventoryError):
    pass


def require(ok, code, message, path=None):
    if not ok:
        raise ArtError(code, message, path)


def plain_json(raw):
    def pairs(items):
        result = dict(items)
        require(len(result) == len(items), "MR_ART_JSON", "Duplicate JSON key.")
        return result

    def nonfinite(_):
        raise ArtError("MR_ART_JSON", "Nonstandard JSON number.")

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite)
    except (ValueError, RecursionError) as exc:
        raise ArtError("MR_ART_JSON", "Invalid UTF-8 JSON.") from exc


def read(root, path, limit):
    parts = relparts(path)
    try:
        with descend(root, parts[:-1]) as parent:
            with file_fd(parent, parts[-1]) as (fd, st):
                require(st.st_size <= limit, "MR_ART_LIMIT", "File exceeds audit limit.", path)
                with os.fdopen(os.dup(fd), "rb") as stream:
                    raw = stream.read(limit + 1)
                require(len(raw) == st.st_size, "MR_ART_LIMIT", "File size changed during audit.", path)
                return raw
    except OSError as exc:
        raise ArtError("MR_ART_IO", "File does not exist or could not be read.", path) from exc


def number(x, lo=1, hi=4096):
    return type(x) is int and lo <= x <= hi


def dimensions(x):
    return isinstance(x, list) and len(x) == 2 and all(number(v) for v in x)


def validate(spec):
    keys = {"frame", "scales", "frames", "alpha", "max_colors", "palette", "origins", "pose"}
    require(isinstance(spec, dict) and spec.keys() == {"version", "profiles", "assets"} and
            type(spec["version"]) is int and spec["version"] == 1,
            "MR_ART_MANIFEST", "Expected version 1, profiles and assets.")
    profiles, assets = spec["profiles"], spec["assets"]
    require(isinstance(profiles, dict) and 0 < len(profiles) <= MAX_ASSETS and
            isinstance(assets, list) and 0 < len(assets) <= MAX_ASSETS,
            "MR_ART_MANIFEST", "Expected between 1 and 128 profiles and assets.")
    for name, p in profiles.items():
        require(plain_text(name, 80) and isinstance(p, dict) and p.keys() <= keys and
                {"frame", "scales", "origins"} <= p.keys(),
                "MR_ART_MANIFEST", "Profile needs frame, scales and origins.")
        require(dimensions(p["frame"]) and isinstance(p["scales"], list) and
                0 < len(p["scales"]) <= 8 and all(number(v, 1, 8) for v in p["scales"]) and
                len(set(p["scales"])) == len(p["scales"]) and
                number(p.get("frames", 1), 1, 256) and
                p.get("alpha", "any") in ("opaque", "cutout", "sprite", "any") and
                number(p.get("max_colors", 1), 1, MAX_PIXELS) and
                isinstance(p["origins"], list) and 0 < len(p["origins"]) <= len(ORIGINS) and
                all(isinstance(v, str) and v in ORIGINS for v in p["origins"]),
                "MR_ART_MANIFEST", "Invalid dimensions, alpha, color or provenance policy.", name)
        palette = p.get("palette", [])
        require(isinstance(palette, list) and len(palette) <= 256 and
                all(isinstance(c, str) and re.fullmatch("#[0-9A-Fa-f]{6}", c) for c in palette) and
                ("palette" not in p or bool(palette)),
                "MR_ART_MANIFEST", "Palette must contain 1–256 explicit #RRGGBB colors.", name)
        if "pose" in p:
            pose = p["pose"]
            require(isinstance(pose, dict) and
                    {"min_alpha", "safe_margin", "min_support_pixels"} <= pose.keys() and
                    pose.keys() <= {"min_alpha", "safe_margin", "min_support_pixels", "max_baseline_error"} and
                    number(pose["min_alpha"], 1, 255) and number(pose["safe_margin"], 0) and
                    number(pose["min_support_pixels"], 1, MAX_PIXELS) and
                    number(pose.get("max_baseline_error", 0), 0),
                    "MR_ART_MANIFEST", "Invalid pose policy.", name)
    records = set()
    for a in assets:
        require(isinstance(a, dict) and {"path", "profile", "provenance"} <= a.keys() and
                a.keys() <= {"path", "profile", "provenance", "sprite"},
                "MR_ART_MANIFEST", "Invalid art asset record.")
        relparts(a["path"])
        require(isinstance(a["profile"], str) and a["profile"] in profiles and
                ("sprite" not in a or plain_text(a["sprite"], 120)) and
                a["path"].lower().endswith(".json" if "sprite" in a else ".png"),
                "MR_ART_MANIFEST", "Expected known profile and either PNG path or scene JSON sprite.", a["path"])
        identity = (a["path"].casefold(), a.get("sprite", "").casefold())
        require(identity not in records, "MR_ART_MANIFEST", "Duplicate art asset entry.", a["path"])
        records.add(identity)
        p = a["provenance"]
        require(isinstance(p, dict) and p.keys() == {"origin", "source", "sha256"} and
                isinstance(p["origin"], str) and p["origin"] in ORIGINS and
                plain_text(p["source"], 1024) and isinstance(p["sha256"], str) and
                bool(re.fullmatch("[0-9a-f]{64}", p["sha256"])),
                "MR_ART_MANIFEST", "Provenance must include origin, source label and lowercase SHA-256.", a["path"])
    return profiles, sorted(assets, key=lambda a: (a["path"], a.get("sprite", "")))


def extract(raw, name):
    if name is None:
        return raw, None, None
    scene = plain_json(raw)
    try:
        if type(scene["version"]) is not int or scene["version"] != 1:
            raise ValueError
        sprite = scene["visual"]["sprites"][name]
        value = sprite["data"]
        declared = [sprite["frame_width"], sprite["frame_height"], sprite["frames"]]
        if not isinstance(value, str) or not value.startswith(PREFIX):
            raise ValueError
        if not all(number(n) for n in declared):
            raise ValueError
        return base64.b64decode(value[len(PREFIX):], validate=True), declared, sprite.get("pivot")
    except (KeyError, TypeError, ValueError) as exc:
        raise ArtError("MR_ART_SPRITE", "Missing or invalid v1 scene PNG sprite declaration.") from exc


def pose_bounds(rgba, profile, scale):
    """Read per-frame alpha support in physical frame coordinates, no resampling."""
    pose = profile["pose"]
    frame_w, frame_h = [v*scale for v in profile["frame"]]
    lookup = [255 if a >= pose["min_alpha"] else 0 for a in range(256)]
    mask = rgba.getchannel("A").point(lookup)
    result = []
    for i in range(profile.get("frames", 1)):
        piece = mask.crop((i*frame_w, 0, (i+1)*frame_w, frame_h))
        box = piece.getbbox()
        result.append({"frame": i, "bounds": list(box) if box else None,
                       "support_pixels": piece.histogram()[255]})
    return result


def measure(raw, palette, remaining, profile):
    try:
        from PIL import Image
    except ImportError as exc:
        raise ArtError("MR_ART_PLATFORM", "Pillow is required for decoded PNG analysis.") from exc
    # Explicitly allow only PNG. verify validates chunks; re-open to decode the pixels.
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as head:
            wh = head.size
            require(0 < wh[0] <= 4096 and 0 < wh[1] <= 4096 and wh[0]*wh[1] <= MAX_PIXELS,
                    "MR_ART_LIMIT", "PNG exceeds 4096 per axis or 4 Mi pixels.")
            require(wh[0]*wh[1] <= remaining, "MR_ART_LIMIT", "Project pixel budget exhausted.")
            require(not head.is_animated, "MR_ART_FORMAT", "Animated PNG is not a static sprite sheet.")
            head.verify()
        with Image.open(io.BytesIO(raw), formats=["PNG"]) as png:
            rgba = png.convert("RGBA")
            data = rgba.tobytes()
            w, h = profile["frame"]
            frames = profile.get("frames", 1)
            scale = next((s for s in profile["scales"] if wh == (w*s*frames, h*s)), None)
            poses = pose_bounds(rgba, profile, scale) if "pose" in profile and scale else None
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ArtError("MR_ART_FORMAT", "Invalid or unsupported static PNG.") from exc
    # One bit per possible RGB value caps the color counter at 2 MiB.
    seen, color_count, alpha = bytearray(1 << 21), 0, [0, 0, 0]
    outside_count, first_outside = 0, None
    for i in range(0, len(data), 4):
        a = data[i+3]
        if a == 0:
            alpha[0] += 1
            continue
        alpha[2 if a == 255 else 1] += 1
        rgb = (data[i] << 16) | (data[i+1] << 8) | data[i+2]
        byte, mask = rgb >> 3, 1 << (rgb & 7)
        if not (seen[byte] & mask):
            seen[byte] |= mask
            color_count += 1
        if palette and rgb not in palette:
            outside_count += 1
            if first_outside is None:
                y, x = divmod(i // 4, wh[0])
                first_outside = {"x": x, "y": y, "rgb": f"#{rgb:06x}"}
    result = {"size": list(wh), "visible_colors": color_count,
              "alpha": dict(zip(("clear", "partial", "opaque"), alpha)),
              "off_palette_pixels": outside_count, "first_off_palette_pixel": first_outside}
    if poses is not None:
        result.update(pose_frames=poses, pose_scale=scale)
    return result


def check_poses(m, pivot, p, add):
    cfg = p["pose"]
    scale = m["pose_scale"]
    w, h = (v * scale for v in p["frame"])
    margin = cfg["safe_margin"] * scale
    support = cfg["min_support_pixels"] * scale * scale
    baseline = cfg.get("max_baseline_error")
    if baseline is not None:
        if (isinstance(pivot, list) and len(pivot) == 2 and
                all(type(v) in (int, float) and -4096 <= v <= 4096 and math.isfinite(v) for v in pivot)):
            pivot_y = pivot[1]
        else:
            pivot_y = None
            add("MR_ART_POSE_PIVOT", "Baseline policy needs a finite pivot in scene frame coordinates.")
    for f in m["pose_frames"]:
        b = f["bounds"]
        witness = {"frame": f["frame"], "bounds": b}
        if not b or f["support_pixels"] < support:
            add("MR_ART_POSE_SUPPORT", "Frame has insufficient silhouette support at the declared alpha.",
                **witness, minimum=support, actual=f["support_pixels"])
        if not b:
            continue
        if min(b[0], b[1], w-b[2], h-b[3]) < margin:
            add("MR_ART_POSE_MARGIN", "Frame silhouette reaches into its reserved safe margin.",
                **witness, minimum=margin)
        if baseline is not None and pivot_y is not None and abs(b[3] - pivot_y) > baseline * scale:
            add("MR_ART_POSE_BASELINE", "Frame silhouette bottom differs from the named ground baseline.",
                **witness, pivot_y=pivot_y, maximum=baseline * scale)


def audit(root, manifest):
    rows, diagnostics = [], []
    with project_root(root) as fd:
        raw = read(fd, manifest, 1024**2)
        profiles, assets = validate(plain_json(raw))
        manifest_sha = hashlib.sha256(raw).hexdigest()
        remaining, pixel_budget = MAX_BYTES_TOTAL, MAX_PIXELS_TOTAL
        for a in assets:
            ident = {"path": a["path"], "sprite": a.get("sprite")}
            row = dict(ident, profile=a["profile"], sha256=None, metrics=None, ok=False)
            rows.append(row)
            start = len(diagnostics)
            p = profiles[a["profile"]]

            def add(code, message, **facts):
                diagnostics.append(dict(ident, severity="error", code=code, message=message, **facts))

            try:
                raw = read(fd, a["path"], min(MAX_FILE, remaining))
                remaining -= len(raw)
                image, declared, pivot = extract(raw, a.get("sprite"))
                row["sha256"] = hashlib.sha256(image).hexdigest()
                if a["provenance"]["sha256"] != row["sha256"]:
                    add("MR_ART_HASH", "PNG differs from its declared provenance SHA-256.")
                if a["provenance"]["origin"] not in p["origins"]:
                    add("MR_ART_ORIGIN", "Declared origin is not permitted by the profile.")
                m = measure(image, {int(c[1:], 16) for c in p.get("palette", [])}, pixel_budget, p)
                row["metrics"] = m
                pixel_budget -= m["size"][0] * m["size"][1]
                w, h = p["frame"]
                f = p.get("frames", 1)
                supported = [[w * s * f, h * s] for s in p["scales"]]
                if m["size"] not in supported:
                    add("MR_ART_SCALE", "PNG size must match sheet geometry at a permitted integer scale.",
                        expected=supported, actual=m["size"])
                if declared is not None and (declared[2] != f or
                        [declared[0] * declared[2], declared[1]] != m["size"]):
                    add("MR_ART_DECLARED_FRAME", "Scene frame metadata disagrees with profile or PNG.",
                        actual=declared, expected_frames=f)
                if "pose_frames" in m:
                    check_poses(m, pivot, p, add)
                alpha, policy = m["alpha"], p.get("alpha", "any")
                transparent_sprite = alpha["clear"] and (alpha["opaque"] or alpha["partial"])
                if ((policy == "opaque" and (alpha["clear"] or alpha["partial"])) or
                        (policy == "cutout" and (not transparent_sprite or alpha["partial"])) or
                        (policy == "sprite" and not transparent_sprite)):
                    add("MR_ART_ALPHA", "Pixels do not meet the transparency policy.", policy=policy)
                if "max_colors" in p and m["visible_colors"] > p["max_colors"]:
                    add("MR_ART_COLOR_COUNT", "Visible RGB count exceeds the profile budget.",
                        maximum=p["max_colors"], actual=m["visible_colors"])
                if m["off_palette_pixels"]:
                    add("MR_ART_PALETTE", "Found visible pixels outside the declared palette.",
                        witness=m["first_off_palette_pixel"], count=m["off_palette_pixels"])
            except InventoryError as exc:
                add(exc.code, str(exc))
            row["ok"] = len(diagnostics) == start
    return {"schema": SCHEMA, "ok": not diagnostics, "manifest_sha256": manifest_sha,
            "assets": rows, "diagnostics": diagnostics}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Project root; no symlinks in its components.")
    parser.add_argument("--manifest", required=True, help="Project-relative art policy JSON.")
    args = parser.parse_args(argv)
    try:
        result = audit(args.root, args.manifest)
    except InventoryError as exc:
        result = {"schema": SCHEMA, "ok": False, "assets": [], "diagnostics": [{
            "severity": "error", "code": exc.code, "path": exc.path, "message": str(exc),
        }]}
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
