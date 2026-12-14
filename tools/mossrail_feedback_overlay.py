"""Separate diagnostic overlays of sampled native 2D observations."""
import hashlib
import io
import math
import os
from pathlib import Path

from PIL import Image, ImageDraw

from asset_inventory import InventoryError, file_fd, project_root
from mossrail_art_check import MAX_FILE, MAX_PIXELS
from mossrail_document import Fault

CODE = "MR_FEEDBACK_SCHEMA"
MAX_ENTITIES = 1024
MAX_ROUTE = 16384
MAX_COORD = 1_000_000
COLORS = {
    "telemetry_aabb":"#25D9FF", "sprite_topmost_bounds":"#69F770",
    "clipped_silhouette":"#FFC857", "covered_sprite":"#FF68CF",
    "fog_filtered_sprite":"#FF6961", "navigation_route":"#C89EFF",
}


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def num(value):
    return type(value) in (int, float) and -MAX_COORD <= value <= MAX_COORD


def vector(value, n, *, ints=False):
    return type(value) is list and len(value) == n and all(
        (not ints or type(x) is int) and num(x) for x in value
    )


def read_png(path):
    path = Path(path)
    try:
        with project_root(path.parent) as fd, file_fd(fd, path.name) as (source, info):
            need(0 < info.st_size <= MAX_FILE, "PNG exceeds the feedback byte budget.")
            with os.fdopen(os.dup(source), "rb") as f:
                blob = f.read(MAX_FILE + 1)
            need(len(blob) == info.st_size, "PNG size changed during feedback.")
        with Image.open(io.BytesIO(blob), formats=("PNG",)) as png:
            w, h = png.size
            need(1 <= w <= 4096 and 1 <= h <= 4096 and w*h <= MAX_PIXELS and png.n_frames == 1,
                 "Expected one image within the feedback pixel budget.")
            png.verify()
        with Image.open(io.BytesIO(blob), formats=("PNG",)) as png:
            return png.convert("RGBA"), hashlib.sha256(blob).hexdigest()
    except (InventoryError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise Fault(CODE, "Could not read a bounded, regular PNG snapshot.") from None


def identities(rows):
    need(type(rows) is list and len(rows) <= MAX_ENTITIES, "Expected a bounded telemetry entity list.")
    seen = set()
    for row in rows:
        ident = row.get("id") if type(row) is dict else None
        need(type(ident) is str and 1 <= len(ident) <= 128 and ident.isprintable() and ident not in seen,
             "Invalid or repeated telemetry entity ID.")
        seen.add(ident)
        yield ident, row


def rectangle(draw, edges, color):
    x0, y0, x1, y1 = edges
    if x1 <= x0 or y1 <= y0:
        return
    draw.rectangle((math.floor(x0), math.floor(y0), math.ceil(x1)-1, math.ceil(y1)-1), outline=color)


def marker(draw, point, color):
    x, y = point
    draw.line((x-3,y,x+3,y), fill=color)
    draw.line((x,y-3,x,y+3), fill=color)


def segment_in_canvas(start, end, width, height):
    """Clip in O(1) per segment before passing viewport coordinates to Pillow."""
    x, y = start
    dx, dy = end[0]-x, end[1]-y
    low, high = 0.0, 1.0
    for p, q in ((-dx,x), (dx,width-1-x), (-dy,y), (dy,height-1-y)):
        if p == 0:
            if q < 0:
                return None
            continue
        if p < 0:
            low = max(low, q/p)
        else:
            high = min(high, q/p)
        if low > high:
            return None
    return (x+low*dx, y+low*dy, x+high*dx, y+high*dy)


def save(images, out_dir):
    path = Path(out_dir)
    filenames = {kind: kind + ".png" for kind in images}
    try:
        path.mkdir(mode=0o700, parents=False, exist_ok=True)
        with project_root(path):
            need(not any((path / name).exists() or (path / name).is_symlink() for name in filenames.values()),
                 "Feedback output files already exist.")
            for kind, name in filenames.items():
                with (path / name).open("xb") as target:
                    images[kind].save(target, format="PNG")
    except (InventoryError, OSError):
        raise Fault(CODE, "Could not write feedback overlays to a separate directory.") from None
    return filenames


def overlays(frame, probe, png_path, out_dir, route=None):
    """Project world-space telemetry AABBs and render coverage into one sampled viewport."""
    need(type(frame) is dict and type(probe) is dict and type(frame.get("frame")) is int
         and frame["frame"] >= 0 and type(probe.get("frame")) is int
         and probe["frame"] == frame["frame"] and type(probe.get("version")) is int
         and probe["version"] == 1, "Native telemetry and visual probe frame numbers must match.")
    resolution, offset = probe.get("resolution"), probe.get("camera_offset")
    need(vector(resolution, 2, ints=True) and all(1 <= n <= 4096 for n in resolution)
         and vector(offset, 2, ints=True) and frame.get("camera") == offset,
         "Native telemetry and visual probe camera geometry must match.")
    image, sha = read_png(png_path)
    need(list(image.size) == resolution, "Screenshot dimensions must match the native visual probe without rescaling.")
    w, h = resolution
    cx, cy = offset
    colliders, coverage = [], []
    hitbox_layer, coverage_layer = image.copy(), image.copy()
    hitboxes, silhouettes = ImageDraw.Draw(hitbox_layer), ImageDraw.Draw(coverage_layer)
    entity_lookup = dict(identities(frame.get("entities")))
    for ident, row in entity_lookup.items():
        if "aabb" not in row:
            continue
        aabb = row["aabb"]
        need(vector(aabb, 4) and aabb[2] >= 0 and aabb[3] >= 0, "Invalid native telemetry AABB.")
        x, y, aw, ah = aabb
        x0, y0, x1, y1 = x-cx, y-cy, x-cx+aw, y-cy+ah
        relation = ("outside" if x1 <= 0 or y1 <= 0 or x0 >= w or y0 >= h else
                    "partial" if x0 < 0 or y0 < 0 or x1 > w or y1 > h else "inside")
        colliders.append({"id":ident, "world_aabb":list(aabb), "screen_aabb":[x0,y0,aw,ah],
                          "viewport_relation":relation})
        rectangle(hitboxes, (x0,y0,x1,y1), COLORS["telemetry_aabb"])

    for ident, row in identities(probe.get("entities")):
        wp, sp = row.get("world_pivot"), row.get("screen_pivot")
        need(ident in entity_lookup and vector(wp, 2, ints=True) and vector(sp, 2, ints=True)
             and [wp[0]-cx, wp[1]-cy] == sp and entity_lookup[ident].get("pivot") == wp,
             "Mismatched native sprite projection.")
        drawn, visible, covered, clipped = (row.get(k) for k in (
            "drawn_pixels_in_canvas", "topmost_sprite_pixels", "covered_by_other_sprites", "clipped_pixels"))
        bounds, fog = row.get("topmost_rect"), row.get("filtered_by_fog_of_war")
        need(all(type(n) is int and 0 <= n <= MAX_PIXELS for n in (drawn, visible, covered, clipped))
             and drawn <= w*h and visible+covered == drawn and type(fog) is bool and "topmost_rect" in row,
             "Invalid native sprite coverage counts.")
        if visible:
            need(vector(bounds, 4, ints=True) and 0 <= bounds[0] < bounds[2] <= w
                 and 0 <= bounds[1] < bounds[3] <= h
                 and visible <= (bounds[2]-bounds[0])*(bounds[3]-bounds[1]),
                 "Invalid topmost sprite bounds.")
            rectangle(silhouettes, bounds, COLORS["sprite_topmost_bounds"])
        else:
            need(bounds is None, "No topmost sprite bounds are expected without visible coverage.")
        for attended, key in ((covered, "covered_sprite"), (clipped, "clipped_silhouette"),
                              (fog, "fog_filtered_sprite")):
            if attended:
                marker(silhouettes, sp, COLORS[key])
        coverage.append({"id":ident, "world_pivot":list(wp), "screen_pivot":list(sp),
                         "drawn_pixels_in_canvas":drawn, "topmost_sprite_pixels":visible,
                         "covered_by_other_sprites":covered, "clipped_pixels":clipped,
                         "filtered_by_fog_of_war":fog, "topmost_rect":list(bounds) if bounds else None})

    images = {"colliders":hitbox_layer, "coverage":coverage_layer}
    navigation = None
    if route is not None:
        need(type(route) is list and 1 <= len(route) <= MAX_ROUTE
             and all(vector(point, 2) for point in route), "Invalid measured navigation route.")
        route_layer = image.copy()
        nav = ImageDraw.Draw(route_layer)
        screen = [[x-cx,y-cy] for x, y in route]
        for a, b in zip(screen, screen[1:]):
            segment = segment_in_canvas(a, b, w, h)
            if segment is not None:
                nav.line(segment, fill=COLORS["navigation_route"])
        marker(nav, screen[0], COLORS["navigation_route"])
        marker(nav, screen[-1], COLORS["navigation_route"])
        images["navigation"] = route_layer
        navigation = {"world_points":[list(point) for point in route], "screen_points":screen}

    return {"frame":frame["frame"], "resolution":resolution, "camera_offset":offset, "source_sha256":sha,
            "legend":dict(COLORS),
            "geometry":{"colliders":colliders, "coverage":coverage, "navigation":navigation},
            "files":save(images, out_dir)}


def lighting_overlay(original, neutral, out_dir):
    """Highlight the measured RGBA difference from a paired neutral render."""
    source, sha = read_png(original)
    alternate, neutral_sha = read_png(neutral)
    need(source.size == alternate.size, "Lighting comparison PNGs must already be aligned and equal sized.")
    w, h = source.size
    left, top, right, bottom = w, h, 0, 0
    a, b = source.tobytes(), alternate.tobytes()
    heat = bytearray(a)
    changed = max_delta = 0
    for i in range(0, len(a), 4):
        if a[i:i+4] == b[i:i+4]:
            continue
        delta = max(abs(a[i+j]-b[i+j]) for j in range(4))
        y, x = divmod(i//4, w)
        changed += 1
        max_delta = max(delta, max_delta)
        left, top, right, bottom = min(left,x), min(top,y), max(right,x+1), max(bottom,y+1)
        heat[i:i+4] = bytes((255, 255-delta, 0, 255))
    overlay = Image.frombytes("RGBA", source.size, bytes(heat))
    return {"resolution":[w,h], "changed_pixels":changed, "max_abs_delta":max_delta,
            "bounds":[left,top,right,bottom] if changed else None, "source_sha256":sha,
            "neutral_sha256":neutral_sha, "file":save({"lighting":overlay}, out_dir)["lighting"]}
