"""Local masked pixel retouch primitives with exact unmasked-byte verification."""

import colorsys
import hashlib

from PIL import Image

_BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
_TAGS = {
    "ramp": {"op", "from", "to"}, "hue": {"op", "degrees"},
    "dither": {"op", "low", "high", "strength_ppm"},
    "outline": {"op", "color", "mode"},
}


def _int(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError("retouch integer outside bounds")
    return value


def _palette(swatches):
    if not isinstance(swatches, (tuple, list)) or not 1 <= len(swatches) <= 256:
        raise ValueError("palette requires 1..256 opaque RGB/RGBA swatches")
    result = []
    for row in swatches:
        if not isinstance(row, (tuple, list)) or len(row) not in (3, 4):
            raise ValueError("invalid palette color")
        rgb = tuple(_int(v, 0, 255) for v in row)
        if len(rgb) == 4 and rgb[3] != 255:
            raise ValueError("palette swatches must be opaque")
        result.append(rgb[:3])
    if len(set(result)) != len(result):
        raise ValueError("palette swatches must be distinct")
    return result


def _adjacent(index, w, h):
    y, x = divmod(index, w)
    if x:
        yield index - 1
    if x + 1 < w:
        yield index + 1
    if y:
        yield index - w
    if y + 1 < h:
        yield index + w


def _form(op, palette):
    if not isinstance(op, dict) or not isinstance(op.get("op"), str):
        raise ValueError("invalid operation")
    tag = op["op"]
    if tag not in _TAGS or op.keys() != _TAGS[tag]:
        raise ValueError("unknown operation or fields")

    def ix(value):
        return _int(value, 0, len(palette)-1)

    if tag == "ramp":
        src, dst = op["from"], op["to"]
        if (not isinstance(src, list) or not isinstance(dst, list)
                or not 1 <= len(src) == len(dst) <= len(palette)):
            raise ValueError("ramps require equal nonempty ordered index lists")
        src, dst = [ix(x) for x in src], [ix(x) for x in dst]
        if len(set(src)) != len(src) or len(set(dst)) != len(dst):
            raise ValueError("a ramp cannot repeat palette indices")
        return tag, {palette[a]: palette[b] for a,b in zip(src,dst)}
    if tag == "hue":
        return tag, _int(op["degrees"], -360, 360)
    if tag == "outline":
        if op["mode"] not in ("inside", "outside"):
            raise ValueError("invalid outline placement")
        return tag, (palette[ix(op["color"])], op["mode"])
    low, high = palette[ix(op["low"])], palette[ix(op["high"])]
    axis = tuple(b-a for a,b in zip(low, high))
    scale = sum(a*a for a in axis)
    if not scale:
        raise ValueError("dither endpoints must differ")
    return tag, (low, high, axis, scale, _int(op["strength_ppm"], 0, 1_000_000))


def edit(image, mask, palette, operations):
    """Return a detached RGBA edit and receipt, with no I/O or resampling.

    Ramp replaces exact RGB matches only; hue snaps to nearest locked RGB;
    dither projects onto the low→high RGB axis and uses global Bayer 4×4.
    Transparent pixels are skipped except outside outlines (explicit alpha 255).
    Outside outlines use only an existing alpha>0 four-neighbor, without wrap.
    """
    if (not isinstance(image, Image.Image) or image.mode != "RGBA" or
            not isinstance(mask, Image.Image) or mask.mode not in ("1", "L") or
            mask.size != image.size):
        raise ValueError("expected same-size RGBA image and binary 1/L mask")
    w,h = image.size
    if not 1 <= w*h <= 1_048_576:
        raise ValueError("pixel edit size outside limits")
    palette = _palette(palette)
    if not isinstance(operations, list) or not 1 <= len(operations) <= 16:
        raise ValueError("pixel edit requires 1..16 operations")
    plan = [_form(op, palette) for op in operations]
    mask_data = mask.convert("L").tobytes()
    if set(mask_data) - {0, 255}:
        raise ValueError("mask must contain binary 0/255 only")
    active = [i for i, cell in enumerate(mask_data) if cell]
    if len(active)*len(plan) > 4_194_304:
        raise ValueError("pixel edit operation budget exceeded")
    rgba = image.tobytes()
    out = bytearray(rgba)
    counts = []

    for tag, args in plan:
        before = bytes(out)
        changes = 0
        nearest = {}
        for index in active:
            off = 4*index
            r,g,b,a = before[off:off+4]
            rgb = (r,g,b)
            result = None
            if tag == "outline":
                color, mode = args
                neighbors = _adjacent(index,w,h)
                if mode == "outside" and not a and any(before[j*4+3] for j in neighbors):
                    result = (*color,255)
                elif mode == "inside" and a:
                    y,x = divmod(index,w)
                    if x in (0,w-1) or y in (0,h-1) or any(not before[j*4+3] for j in neighbors):
                        result = (*color,a)
            elif a:
                if tag == "ramp" and rgb in args:
                    result = (*args[rgb],a)
                elif tag == "hue":
                    if rgb not in nearest:
                        if len(nearest) >= 65_536 or (len(nearest)+1)*len(palette) > 4_194_304:
                            raise ValueError("hue palette search budget exceeded")
                        hh,s,v = colorsys.rgb_to_hsv(*(c/255 for c in rgb))
                        target = tuple(round(c*255) for c in colorsys.hsv_to_rgb((hh+args/360)%1,s,v))
                        nearest[rgb] = min(palette,key=lambda p: sum((c-t)**2 for c,t in zip(p,target)))
                    result = (*nearest[rgb],a)
                elif tag == "dither":
                    low,high,axis,scale,strength = args
                    y,x = divmod(index,w)
                    projection = max(0,min(scale,sum((c-l)*v for c,l,v in zip(rgb,low,axis))))
                    # At zero strength use 1/2, at one use Bayer cell centers.
                    threshold = 16_000_000 + (2*_BAYER[y%4][x%4]-15)*strength
                    result = (*(high if projection*32_000_000 >= scale*threshold else low),a)
            if result is not None and result != (r,g,b,a):
                out[off:off+4] = bytes(result)
                changes += 1
        counts.append({"op": tag, "pixels_changed": changes})
    changed = sum(rgba[i:i+4] != out[i:i+4] for i in range(0,len(rgba),4))
    unmasked = sum(0 == m and rgba[4*i:4*i+4] != out[4*i:4*i+4] for i,m in enumerate(mask_data))
    if unmasked:
        raise RuntimeError("unmasked RGBA invariant failed")
    result = Image.frombytes("RGBA", (w,h), bytes(out))
    return result, {"schema": "mossrail.studio-pixel-edit-report/v1", "size": [w,h],
                    "masked_pixels": len(active), "changed_pixels": changed,
                    "unmasked_rgba_equal": True, "operations": counts,
                    "input_rgba_sha256": hashlib.sha256(rgba).hexdigest(),
                    "output_rgba_sha256": hashlib.sha256(out).hexdigest(),
                    "mask_l8_sha256": hashlib.sha256(mask_data).hexdigest()}
