"""World-to-pixel projection and bounded native-resolution 2D postprocessing."""
import math

from PIL import Image

from mossrail_document import fail

MAX_COORD = 1_000_000
MAX_AXIS = 4096
MAX_PIXELS = 4_194_304
MAX_PALETTE_WORK = 32 * 1024 * 1024
PPM = 1_000_000


def need(ok, message):
    if not ok:
        fail("MR_RENDER2D_CAMERA", message)


def numeric(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def project(x, y, camera, parallax=1, pixel_snap=True):
    """Project with an integer zoom; optional snap rounds half toward +∞."""
    if camera is None:
        camera = {}
    need(type(camera) is dict and camera.keys() <= {"x", "y", "zoom"}
         and numeric(x, -MAX_COORD, MAX_COORD) and numeric(y, -MAX_COORD, MAX_COORD)
         and numeric(parallax, 0, 4) and type(pixel_snap) is bool,
         "Invalid bounded 2D camera, point, parallax or snapping setting.")
    cx, cy, zoom = camera.get("x", 0), camera.get("y", 0), camera.get("zoom", 1)
    need(numeric(cx, -MAX_COORD, MAX_COORD) and numeric(cy, -MAX_COORD, MAX_COORD)
         and integer(zoom, 1, 8), "Camera origin must be finite and zoom an integer from 1 to 8.")
    out = ((x - cx * parallax) * zoom, (y - cy * parallax) * zoom)
    return tuple(math.floor(value + .5) for value in out) if pixel_snap else out


def dimensions(width, height):
    need(1 <= width <= MAX_AXIS and 1 <= height <= MAX_AXIS and width * height <= MAX_PIXELS,
         "Postprocess image exceeds its native pixel budget.")


def color(value):
    return type(value) is list and len(value) == 3 and all(integer(v, 0, 255) for v in value)


def clamp(value):
    return max(0, min(255, value))


def validate_ops(ops, width, height):
    need(type(ops) is list and len(ops) <= 8, "Expected at most eight 2D postprocessing operations.")
    palette_work = 0
    for op in ops:
        need(type(op) is dict, "Invalid 2D postprocessing operation.")
        kind = op.get("kind")
        if kind == "scale":
            need(op.keys() == {"kind", "factor"} and integer(op["factor"], 1, 8),
                 "Nearest scaling requires an integer factor from 1 to 8.")
            width *= op["factor"]
            height *= op["factor"]
            dimensions(width, height)
        elif kind == "palette":
            need(op.keys() == {"kind", "colors"} and type(op["colors"]) is list
                 and 1 <= len(op["colors"]) <= 64 and all(color(rgb) for rgb in op["colors"]),
                 "Palette replacement needs one to 64 integer RGB entries.")
            palette_work += width * height * len(op["colors"])
            need(palette_work <= MAX_PALETTE_WORK, "Palette replacement exceeds its comparison budget.")
        elif kind == "grade":
            need(op.keys() == {"kind", "light_rgb", "light_strength_ppm", "saturation_pct", "contrast_pct"}
                 and color(op["light_rgb"]) and integer(op["light_strength_ppm"], 0, PPM)
                 and integer(op["saturation_pct"], 0, 200) and integer(op["contrast_pct"], 0, 200),
                 "Color grade requires bounded tint, strength, saturation and contrast.")
        else:
            need(False, "Unknown 2D postprocessing operation.")


def grade(rgb, gains, saturation, contrast):
    lit = [c * gain // (255 * PPM) for c, gain in zip(rgb, gains)]
    y = (299 * lit[0] + 587 * lit[1] + 114 * lit[2]) // 1000
    intermediate = [clamp(y + (c-y) * saturation // 100) for c in lit]
    return tuple(clamp(128 + (c-128) * contrast // 100) for c in intermediate)


def postprocess(im, ops):
    """Return an independent RGBA image, preserving alpha through color ops."""
    need(isinstance(im, Image.Image), "Postprocessing requires a Pillow image.")
    dimensions(*im.size)
    validate_ops(ops, *im.size)
    image = im.convert("RGBA")
    for op in ops:
        kind = op["kind"]
        if kind == "scale":
            f = op["factor"]
            if f != 1:
                image = image.resize((image.width * f, image.height * f), Image.Resampling.NEAREST)
            continue
        if kind == "palette":
            colors = [tuple(rgb) for rgb in op["colors"]]

            def convert(rgb):
                return min(colors, key=lambda c: sum((a-b)**2 for a, b in zip(rgb, c)))
        else:
            gains = [255 * PPM + op["light_strength_ppm"] * (c - 255) for c in op["light_rgb"]]
            saturation, contrast = op["saturation_pct"], op["contrast_pct"]
            if gains == [255 * PPM] * 3 and saturation == contrast == 100:
                continue

            def convert(rgb):
                return grade(rgb, gains, saturation, contrast)
        values = bytearray(image.tobytes())
        cache = {}
        for i in range(0, len(values), 4):
            if values[i+3] == 0:
                continue
            rgb = tuple(values[i:i+3])
            changed = cache.get(rgb)
            if changed is None:
                changed = bytes(convert(rgb))
                if len(cache) < 65_536:
                    cache[rgb] = changed
            values[i:i+3] = changed
        image = Image.frombytes("RGBA", image.size, bytes(values))
    return image
