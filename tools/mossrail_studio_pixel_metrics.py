"""Exact pixel-art measurements over decoded RGBA; no filesystem access."""
from hashlib import sha256
import re

from mossrail_document import Fault

MAX_PIXELS = 1024**2
HEX = re.compile(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?\Z")


def _need(ok, message, code="SCHEMA"):
    if not ok:
        raise Fault("MR_STUDIO_PIXEL_" + code, message)


def _pixels(image):
    from PIL import Image

    _need(isinstance(image, Image.Image) and image.mode == "RGBA", "Expected a decoded Pillow RGBA image.")
    w, h = image.size
    _need(0 < w <= 4096 and 0 < h <= 4096 and w * h <= MAX_PIXELS,
          "Pixel measurement size outside bounds.", "LIMIT")
    return w, h, image.tobytes()


def _witness_limit(value):
    _need(type(value) is int and 0 <= value <= 256, "Witness limit must be in 0..256.")


def _rgba(raw, index):
    return list(raw[4*index:4*index+4])


def _clusters(raw, w, h, seen, start):
    """Flood one exact RGBA component; equal RGB with different alpha stays separate."""
    i = 4 * start
    color = raw[i:i+4]
    stack = [start]
    seen[start] = 1
    x0 = x1 = start % w
    y0 = y1 = start // w
    count = 0
    while stack:
        index = stack.pop()
        x, y = index % w, index // w
        x0, x1, y0, y1 = min(x0, x), max(x1, x), min(y0, y), max(y1, y)
        count += 1
        for adjacent, valid in ((index-1, x > 0), (index+1, x+1 < w),
                                (index-w, y > 0), (index+w, y+1 < h)):
            if valid and not seen[adjacent] and raw[4*adjacent:4*adjacent+4] == color:
                seen[adjacent] = 1
                stack.append(adjacent)
    return {"rgba": list(color), "pixels": count, "bounds_xyxy": [x0, y0, x1+1, y1+1]}


def analyze(image, *, scale=1, anchor=(0, 0), palette=None, witness_limit=64):
    """Audit nearest blocks, integer anchor, visible locked palette and color islands."""
    w, h, raw = _pixels(image)
    _witness_limit(witness_limit)
    _need(type(scale) is int and 1 <= scale <= 64, "Scale must be an integer in 1..64.")
    _need(type(anchor) in (list, tuple) and len(anchor) == 2
          and all(type(v) is int and -4096 <= v <= 4096 for v in anchor),
          "Expected explicit integer anchor coordinates.")
    _need(palette is None or type(palette) is list and 1 <= len(palette) <= 256
          and all(type(v) is str and HEX.fullmatch(v) for v in palette)
          and len({v.lower() for v in palette}) == len(palette),
          "Palette must be absent or a bounded unique list of #RRGGBB/#RRGGBBAA.")
    allowed = {bytes.fromhex(v[1:]) for v in palette or []}
    alpha = raw[3::4]
    alpha_zero, alpha_full = alpha.count(0), alpha.count(255)
    off_palette = []
    off_count = 0
    seen = bytearray(w*h)
    examples = []
    count = largest = 0
    for i, a in enumerate(alpha):
        if not a:
            continue
        pos = 4*i
        if palette is not None and raw[pos:pos+3] not in allowed and raw[pos:pos+4] not in allowed:
            off_count += 1
            if len(off_palette) < witness_limit:
                off_palette.append({"x": i % w, "y": i // w, "rgba": _rgba(raw, i)})
        if not seen[i]:
            cluster = _clusters(raw, w, h, seen, i)
            count += 1
            largest = max(largest, cluster["pixels"])
            if len(examples) < witness_limit:
                examples.append(cluster)
    dimensions_aligned = w % scale == 0 and h % scale == 0
    anchor_aligned = all(v % scale == 0 for v in anchor)
    block_errors, blocks = 0, []
    if scale > 1:
        for y in range(0, h-h%scale, scale):
            for x in range(0, w-w%scale, scale):
                pos = (y*w+x)*4
                first = raw[pos:pos+4]
                block_row = first * scale
                mismatch = next((dy for dy in range(scale)
                                 if raw[pos+dy*w*4:pos+dy*w*4+4*scale] != block_row), None)
                if mismatch is not None:
                    block_errors += 1
                    if len(blocks) < witness_limit:
                        dy = mismatch
                        dx = next(d for d in range(scale)
                                  if raw[pos+(dy*w+d)*4:pos+(dy*w+d)*4+4] != first)
                        blocks.append({"block_origin": [x,y], "at": [x+dx,y+dy],
                                       "expected_rgba": list(first), "actual_rgba": _rgba(raw,(y+dy)*w+x+dx)})
    return {
        "schema": "mossrail.studio-pixel-metrics/v1", "size": [w,h], "rgba_sha256": sha256(raw).hexdigest(),
        "grid": {"scale": scale, "anchor": list(anchor), "anchor_aligned": anchor_aligned,
                 "dimensions_aligned": dimensions_aligned, "violating_blocks": block_errors,
                 "witnesses": blocks, "passed": anchor_aligned and dimensions_aligned and block_errors == 0},
        "alpha": {"transparent": alpha_zero, "partial": w*h-alpha_zero-alpha_full, "opaque": alpha_full},
        "palette": {"locked": palette is not None, "off_palette_pixels": off_count, "witnesses": off_palette,
                    "transparent_pixels_ignored": True, "passed": off_count == 0},
        "clusters": {"count": count, "largest_pixels": largest, "connectivity": 4,
                     "same_exact_rgba": True, "transparent_pixels_ignored": True, "examples": examples},
    }


def inspect_pixel(image, x, y):
    w, h, raw = _pixels(image)
    _need(type(x) is int and type(y) is int and 0 <= x < w and 0 <= y < h, "Pixel outside image bounds.")
    index = y*w+x
    color = _rgba(raw,index)
    return {"x": x, "y": y, "rgba": color, "visible": color[3] > 0,
            "cluster": _clusters(raw,w,h,bytearray(w*h),index)}


def compare(candidate, reference, *, reference_sha256, witness_limit=64):
    """Compare in the authorized reference's native original pixel grid."""
    _witness_limit(witness_limit)
    rw, rh, original = _pixels(reference)
    actual = sha256(original).hexdigest()
    _need(type(reference_sha256) is str and actual == reference_sha256,
          "Reference RGBA differs from its explicitly expected SHA-256.", "PIN")
    w, h, current = _pixels(candidate)
    _need((w,h)==(rw,rh),"Reference dimensions differ; resampling is not permitted.","SIZE")
    min_x, min_y, max_x, max_y = w,h,-1,-1
    count=0
    witnesses=[]
    for i in range(w*h):
        at=4*i
        if current[at:at+4]==original[at:at+4]:
            continue
        count+=1; x,y=i%w,i//w
        min_x,min_y,max_x,max_y=min(x,min_x),min(y,min_y),max(x,max_x),max(y,max_y)
        if len(witnesses)<witness_limit:
            witnesses.append({"x":x,"y":y,"reference_rgba":_rgba(original,i),"candidate_rgba":_rgba(current,i)})
    return {"schema":"mossrail.studio-pixel-compare/v1","size":[w,h],"reference_rgba_sha256":actual,
            "candidate_rgba_sha256":sha256(current).hexdigest(),"different_pixels":count,
            "bounds_xyxy":[min_x,min_y,max_x+1,max_y+1] if count else None,"witnesses":witnesses,
            "equal":count==0,"comparison":"exact-rgba-including-transparent-rgb"}
