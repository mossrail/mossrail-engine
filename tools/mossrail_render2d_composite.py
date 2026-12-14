"""Straight-alpha 2D blending with destination clips and local source masks."""
from PIL import Image

from mossrail_document import Fault

MODES = frozenset(("normal", "add", "multiply", "screen"))


def require(ok, message):
    if not ok:
        raise Fault("MR_RENDER2D_COMPOSITE", message)


def integer(value):
    return type(value) is int and -(2**31) <= value < 2**31


def rounded(value, divisor):
    return (value + divisor // 2) // divisor


def pixel(dst, src, coverage, mode):
    """Blend channel terms before normalization, with one final byte rounding.

    If s and d are effective normalized source/destination opacities, the
    premultiplied output colors are (1-d)s Cs + (1-s)d Cd + sd B(Cs,Cd).
    """
    # Keep the mask/source product exact: sa uses denominator 255**2
    # while da uses 255. A tiny source coverage must not round away before
    # affecting color on an already-opaque backdrop.
    sa = src[3] * coverage
    if sa == 0:
        return dst
    da = dst[3]
    if da == 0:
        opacity = rounded(sa, 255)
        return (*src[:3], opacity) if opacity else dst
    out_alpha = sa * 255 + da * (65_025 - sa)
    source_weight = sa * (255 - da) * 255
    dest_weight = da * (65_025 - sa) * 255
    intersection = sa * da
    blend_divisor = out_alpha * 255
    out = []
    for d, s in zip(dst[:3], src[:3]):
        if mode == "multiply":
            b = s * d
        elif mode == "screen":
            b = 255 * 255 - (255 - s) * (255 - d)
        elif mode == "add":
            b = min(255, s + d) * 255
        else:
            b = s * 255
        color = s * source_weight + d * dest_weight + b * intersection
        out.append(rounded(color, blend_divisor))
    return (*out, rounded(out_alpha, 65_025))


def composite(target, sprite, x, y, *, mode="normal", clip=None, mask=None):
    """Modify an RGBA target in place and return it.

    x/y are the sprite's top-left in destination pixels. An optional half-open
    (x,y,width,height) clip is also in destination pixels. An optional L or
    RGBA (alpha channel) mask multiplies source coverage without shifting its
    origin or replacing its alpha. The caller controls image allocation.
    """
    require(isinstance(target, Image.Image) and target.mode == "RGBA"
            and isinstance(sprite, Image.Image) and sprite.mode == "RGBA",
            "Expected an RGBA target and sprite.")
    require(type(mode) is str and mode in MODES and integer(x) and integer(y),
            "Invalid blend mode or integer destination coordinates.")
    require(clip is None or (type(clip) in (list, tuple) and len(clip) == 4
            and all(map(integer, clip)) and clip[2] >= 0 and clip[3] >= 0),
            "Expected a bounded half-open destination clip.")
    require(mask is None or (isinstance(mask, Image.Image) and mask.mode in ("L", "RGBA")
            and mask.size == sprite.size), "Expected a sprite-sized L or RGBA mask.")

    left, top = max(0, x), max(0, y)
    right, bottom = min(target.width, x + sprite.width), min(target.height, y + sprite.height)
    if clip is not None:
        cx, cy, width, height = clip
        left, top = max(left, cx), max(top, cy)
        right, bottom = min(right, cx + width), min(bottom, cy + height)
    if left >= right or top >= bottom:
        return target

    # Identical object aliasing must not make drawing order change source data.
    if sprite is target:
        sprite = sprite.copy()
    if mask is not None and mask.mode == "RGBA":
        mask = mask.getchannel("A")
    src, dst = sprite.load(), target.load()
    coverage = None if mask is None else mask.load()
    for yy in range(top, bottom):
        sy = yy - y
        for xx in range(left, right):
            sx = xx - x
            rgba = src[sx, sy]
            if rgba[3]:
                amount = 255 if coverage is None else coverage[sx, sy]
                if amount:
                    dst[xx, yy] = pixel(dst[xx, yy], rgba, amount, mode)
    return target
