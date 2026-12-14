"""Deterministic adaptive-quality decisions and exact requested-work counts."""

from hashlib import sha256
import re

from mossrail_document import decode, fail

PPM = 1_000_000
ID = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")


def need(ok, message):
    if not ok:
        fail("MR_OPTIMIZE_QUALITY", message)


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def run(root, spec):
    """Replay timing inputs and optionally actuate reduced presentation buffers."""
    required = {
        "width", "height", "target_us", "downgrade_after", "upgrade_after",
        "headroom_ppm", "presets", "frames", "minimum", "initial",
    }
    need(type(spec) is dict and required <= spec.keys() <= required | {"scene", "ui_scene"}
         and ("ui_scene" not in spec or "scene" in spec)
         and all(type(spec[key]) is str for key in ("scene", "ui_scene") if key in spec),
         "Invalid adaptive-quality plan fields.")
    width, height, target = spec["width"], spec["height"], spec["target_us"]
    down, up, headroom = (spec[k] for k in ("downgrade_after", "upgrade_after", "headroom_ppm"))
    need(integer(width, 1, 8192) and integer(height, 1, 8192) and integer(target, 1, 10_000_000),
         "Invalid base resolution or frame-time budget.")
    need(integer(down, 1, 120) and integer(up, 1, 120) and integer(headroom, 1, PPM - 1),
         "Invalid quality hysteresis.")
    presets, frames = spec["presets"], spec["frames"]
    need(type(presets) is list and 1 <= len(presets) <= 8 and
         type(frames) is list and 1 <= len(frames) <= 512, "Invalid preset or frame count.")
    indexes, previous = {}, None
    for i, preset in enumerate(presets):
        need(type(preset) is dict and preset.keys() == {"id", "scale_ppm", "particle_limit", "ui_interval"},
             "Invalid quality preset fields.")
        name, scale, limit, interval = (preset[k] for k in ("id", "scale_ppm", "particle_limit", "ui_interval"))
        need(identifier(name) and name not in indexes and integer(scale, 250_000, PPM) and
             integer(limit, 0, 100_000) and integer(interval, 1, 120), "Invalid quality preset.")
        quality = (scale, limit, -interval)
        need(previous is None or quality != previous and all(a >= b for a, b in zip(quality, previous)),
             "Presets must strictly improve one budget without worsening another.")
        indexes[name] = i
        previous = quality
    floor_name, initial_name = spec["minimum"], spec["initial"]
    need(identifier(floor_name) and identifier(initial_name) and floor_name in indexes and
         initial_name in indexes and indexes[initial_name] >= indexes[floor_name], "Invalid protected minimum or initial preset.")
    for f in frames:
        need(type(f) is dict and f.keys() == {"frame_us", "particles", "ui_dirty"} and
             integer(f["frame_us"], 0, 10_000_000) and integer(f["particles"], 0, 100_000) and
             type(f["ui_dirty"]) is bool, "Invalid frame timing or requested work.")

    floor, initial = indexes[floor_name], indexes[initial_name]
    active, over, under = initial, 0, 0
    totals = {label: {"pixels": 0, "particles": 0, "ui_updates": 0} for label in ("baseline", "adaptive")}
    last_ui = {label: None for label in totals}
    rows, transitions = [], []

    def work(frame, p, label, i):
        w, h = (max(1, d * p["scale_ppm"] // PPM) for d in (width, height))
        update = frame["ui_dirty"] or last_ui[label] is None or i - last_ui[label] >= p["ui_interval"]
        if update:
            last_ui[label] = i
        counts = {"pixels": w * h, "particles": min(frame["particles"], p["particle_limit"]), "ui_updates": int(update)}
        for k, v in counts.items():
            totals[label][k] += v
        return {"preset": p["id"], "resolution": [w, h], **counts}

    for i, frame in enumerate(frames):
        rows.append({"frame": i, "frame_us": frame["frame_us"], "ui_dirty": frame["ui_dirty"],
                     "baseline": work(frame, presets[initial], "baseline", i),
                     "adaptive": work(frame, presets[active], "adaptive", i)})
        frame_us, before = frame["frame_us"], active
        if frame_us > target:
            over, under = over + 1, 0
            if over >= down and active > floor:
                active -= 1
        elif frame_us * PPM < target * headroom:
            over, under = 0, under + 1
            if under >= up and active < len(presets) - 1:
                active += 1
        else:
            over, under = 0, 0
        if active != before:
            transitions.append({"observed_at": i, "applies_at": i + 1,
                                "from": presets[before]["id"], "to": presets[active]["id"],
                                "cause": "over_budget" if active < before else "headroom"})
            over, under = 0, 0

    pixels = exercise(root, spec, rows) if "scene" in spec else None
    return {"schema": "mossrail.adaptive-quality-report/v1", "frames": rows, "transitions": transitions,
            "totals": totals, "saved": {k: v - totals["adaptive"][k] for k, v in totals["baseline"].items()},
            "minimum": floor_name, "initial": initial_name, "next_preset": presets[active]["id"],
            "pixel_evidence": pixels,
            "scope": "Timing observations are supplied, not measured FPS. Pixel evidence states whether raster work was performed directly at reduced resolution or resampled afterward."}


def exercise(root, spec, rows):
    from PIL import Image
    from mossrail_render2d import frame

    need(root is not None and hasattr(root, "read"), "Pixel evidence requires an accessible workspace.")
    size = (spec["width"], spec["height"])
    need(size[0] * size[1] <= 262_144, "Pixel-evidence resolution exceeds 262144 pixels.")
    scene_raw = root.read(spec["scene"], 512 * 1024)[0]
    scene = decode(scene_raw)
    straight = prepare_direct(scene, root)
    hud_raw = root.read(spec["ui_scene"], 512 * 1024)[0] if "ui_scene" in spec else None
    hud = decode(hud_raw) if hud_raw is not None else None
    picks = {0, len(rows) - 1}
    first_changed = next((r["frame"] for r in rows if r["adaptive"]["resolution"] != r["baseline"]["resolution"]), None)
    if first_changed is not None:
        picks.add(first_changed)
    evidence = []
    for tick in sorted(picks):
        native, native_report = frame(scene, root, tick)
        need(native.size == size, "Pixel-evidence scene present size must match base resolution.")
        overlay = None
        if hud is not None:
            overlay, _ = frame(hud, root, tick)
            need(overlay.size == size, "Protected UI present size must match base resolution.")
        row = {"frame": tick, "native_rgba_sha256": sha256(native.tobytes()).hexdigest(),
               "native_raster_work": native_report["raster_work"],
               "ui_rgba_sha256": sha256(overlay.tobytes()).hexdigest() if overlay is not None else None}
        finals = []
        for label in ("baseline", "adaptive"):
            target = tuple(rows[tick][label]["resolution"])
            if straight is None:
                reduced = native.resize(target, Image.Resampling.NEAREST)
                work_pixels = None
            else:
                reduced, work_pixels = direct_buffer(straight, size, target)
            final = reduced.resize(size, Image.Resampling.NEAREST)
            if overlay is not None:
                final = Image.alpha_composite(final, overlay)
            finals.append(final.tobytes())
            row[label] = {"size": list(reduced.size), "rgba_buffer_bytes": reduced.width * reduced.height * 4,
                          "direct_raster_pixels": work_pixels,
                          "rgba_sha256": sha256(reduced.tobytes()).hexdigest(),
                          "composited_rgba_sha256": sha256(finals[-1]).hexdigest()}
        a, b = finals
        row["changed_present_pixels"] = sum(a[i:i+4] != b[i:i+4] for i in range(0, len(a), 4))
        evidence.append(row)
    method = ("Draw pinned sprites directly into a reduced RGBA target; compare to independently rendered native full-size frame."
              if straight is not None else "Actual native-size render2d graph; nearest resample into different RGBA buffers.")
    return {"scene_sha256": sha256(scene_raw).hexdigest(), "ui_scene_sha256": sha256(hud_raw).hexdigest() if hud_raw is not None else None,
            "direct": straight is not None, "frames": evidence,
            "method": method + " Restore presentation size before optional equally sized unscaled UI composite."}


def prepare_direct(scene, root):
    """Allow only a single plain CPU sprite pass; other graphs keep their native pipeline."""
    from mossrail_render2d_atlas import atlas

    if type(scene) is not dict or type(scene.get("passes")) is not list or len(scene["passes"]) != 1:
        return None
    p = scene["passes"][0]
    if type(p) is not dict or not p.keys() <= {"id", "size", "clear", "commands", "backend"}:
        return None
    commands = p.get("commands", [])
    if (p.get("backend", "cpu") != "cpu" or type(commands) is not list or len(commands) > 256 or
            not all(type(c) is dict and c.keys() == {"sprite", "at"} and identifier(c["sprite"])
                    and type(c["at"]) is list and len(c["at"]) == 2
                    and all(integer(v, -100000, 100000) for v in c["at"]) for c in commands)):
        return None
    textures, _ = atlas(scene, root)
    return p.get("clear", [0, 0, 0, 0]), [(textures.get(c["sprite"]), c["at"]) for c in commands]


def direct_buffer(prepared, size, target):
    from PIL import Image
    from mossrail_render2d_composite import composite

    clear, commands = prepared
    sw, sh = size
    w, h = target
    dst = Image.new("RGBA", target, tuple(clear))
    work = w*h
    for sprite, (x, y) in commands:
        x0, y0 = x*w//sw, y*h//sh
        tw, th = max(1, (x+sprite.width)*w//sw - x0), max(1, (y+sprite.height)*h//sh - y0)
        visible = max(0, min(x0+tw, w)-max(x0, 0))*max(0, min(y0+th, h)-max(y0, 0))
        if visible:
            if sprite.size != (tw, th):
                sprite = sprite.resize((tw, th), Image.Resampling.NEAREST)
            composite(dst, sprite, x0, y0)
            work += visible
    return dst, work
