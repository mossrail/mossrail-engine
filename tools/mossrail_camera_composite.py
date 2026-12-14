"""Pixel-exact layout of existing native indexed camera outputs."""
import re

from PIL import Image
from mossrail_document import Fault


WIDTH, HEIGHT = 320, 180
PIXELS = WIDTH * HEIGHT
MAX_CHANNELS = 16
MAX_WINDOWS = 16
FIELDS = {"channel", "x", "y", "w", "h"}
CHANNEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
CODE = "MR_CAMERA_LAYOUT"


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def range_int(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def identifier(key):
    return range_int(key, 0, 63) or (type(key) is str and CHANNEL.fullmatch(key) is not None)


def compose(frames, palette, layout):
    """Return a new 320×180 RGB image; later rectangles overwrite earlier ones.

    Input frames are actual row-major 8-bit palette index bytes. Resizing
    uses Pillow's center-sampled nearest neighbor; no filtering, alpha
    blending, external assets or synthesis. Uncovered canvas is RGB black.
    """
    need(type(palette) in (list, tuple) and 1 <= len(palette) <= 256 and all(
        type(color) in (list, tuple) and len(color) == 3 and all(range_int(v, 0, 255) for v in color)
        for color in palette), "Expected 1–256 literal RGB palette entries.")
    need(type(frames) is dict and 1 <= len(frames) <= MAX_CHANNELS and all(
        identifier(key) and type(data) is bytes and len(data) == PIXELS and max(data) < len(palette)
        for key, data in frames.items()), "Expected bounded indexed native frames and known palette slots.")
    need(type(layout) is list and 1 <= len(layout) <= MAX_WINDOWS, "Expected 1–16 camera windows.")
    windows = []
    for window in layout:
        need(type(window) is dict and window.keys() == FIELDS, "Unexpected camera window fields.")
        channel, x, y, w, h = (window[name] for name in ("channel", "x", "y", "w", "h"))
        need(identifier(channel) and channel in frames, "Camera window refers to an unavailable channel.")
        need(range_int(x, 0, WIDTH - 1) and range_int(y, 0, HEIGHT - 1)
             and range_int(w, 1, WIDTH - x) and range_int(h, 1, HEIGHT - y),
             "Camera window must fit entirely inside the 320×180 canvas.")
        windows.append((channel, x, y, w, h))

    table = bytes(value for color in palette for value in color)
    images = {}
    output = Image.new("RGB", (WIDTH, HEIGHT), (0, 0, 0))
    for channel, x, y, w, h in windows:
        if channel not in images:
            indexed = Image.frombytes("P", (WIDTH, HEIGHT), frames[channel])
            indexed.putpalette(table)
            images[channel] = indexed
        image = images[channel].resize((w, h), resample=Image.Resampling.NEAREST).convert("RGB")
        output.paste(image, (x, y))
    return output
