"""Read-only, pixel-preserving contact-sheet extraction and silhouette metrics."""

from collections import Counter
import hashlib
from io import BytesIO
import struct

from PIL import Image

ROLES = (
    "front", "profile", "back", "neutral", "happy", "worried",
    "rain", "winter", "environment",
)
_PNG = b"\x89PNG\r\n\x1a\n"


def _pixel_mask(crop):
    w, h = crop.size
    pixels = list(crop.getdata())
    opaque = sum(px[3] >= 128 for px in pixels)
    if opaque < len(pixels):
        return "alpha>=128", (px[3] >= 128 for px in pixels), None
    perimeter = [pixels[x] for x in range(w)] + [
        pixels[(h - 1) * w + x] for x in range(w)
    ] + [pixels[y*w + x] for y in range(1, h-1) for x in (0, w-1)]
    # Select the dominant flat backdrop by clustering perimeter RGB in 5-bit bins.
    groups = Counter(tuple(c//8 for c in px[:3]) for px in perimeter)
    chosen, count = min(groups.items(), key=lambda pair: (-pair[1], pair[0]))
    if count * 100 < len(perimeter) * 35:
        return "opaque-backdrop-unresolved", None, None
    rgbs = [px[:3] for px in perimeter if tuple(c//8 for c in px[:3]) == chosen]
    bg = [sorted(px[i] for px in rgbs)[len(rgbs)//2] for i in range(3)]
    return ("estimated-flat-backdrop", (sum((a-b)**2 for a,b in zip(px, bg)) > 24**2
                                          for px in pixels),
            {"rgb": bg, "border_share_ppm": count*1_000_000//len(perimeter),
             "rgb_distance_threshold": 24})


def _metrics(crop):
    w, h = crop.size
    mode, mask, backdrop = _pixel_mask(crop)
    bounds = None
    n = None
    if mask is not None:
        left, top, right, bottom = w, h, -1, -1
        n = 0
        for i, present in enumerate(mask):
            if present:
                n += 1
                y, x = divmod(i, w)
                left, top = min(left, x), min(top, y)
                right, bottom = max(right, x), max(bottom, y)
        if n:
            bounds = [left, top, right+1, bottom+1]
    return {"size": [w, h], "mask": mode, "backdrop": backdrop,
            "visible_bbox_xyxy": bounds, "visible_pixels": n,
            "visible_fill_ppm": None if n is None else n*1_000_000//(w*h)}


def _spread(values, denominator):
    return (max(values)-min(values))*1_000_000//max(1, denominator)


def inspect_sheet(source: bytes, *, border_px=0, roles=None):
    """Return (role -> lossless PNG bytes, metrics); do not write to disk.

    Boxes are half-open. Original RGB/RGBA sample values are not resampled.
    Backdrop-derived bounds are approximate and may include titles/props.
    """
    if (not isinstance(source, bytes) or not 33 <= len(source) <= 24*1024*1024 or
            source[:16] != _PNG + b"\x00\x00\x00\x0dIHDR"):
        raise ValueError("expected bounded PNG contact sheet")
    w, h = struct.unpack_from(">II", source, 16)
    if not (96 <= w <= 4096 and 96 <= h <= 4096 and w*h <= 10_000_000):
        raise ValueError("contact sheet size outside limits")
    if type(border_px) is not int or not 0 <= border_px <= 96:
        raise ValueError("invalid per-cell border")
    if roles is None:
        roles = ROLES
    if (not isinstance(roles, (tuple, list)) or len(roles) != 9 or
            any(not isinstance(role, str) or role not in ROLES for role in roles) or
            len(set(roles)) != 9):
        raise ValueError("roles must enumerate the nine declared panel roles once")
    cw, ch = w//3, h//3
    ox, oy = (w-3*cw)//2, (h-3*ch)//2
    if min(cw, ch) - 2*border_px < 16:
        raise ValueError("cell too small after inset")
    try:
        with Image.open(BytesIO(source), formats=["PNG"]) as im:
            if getattr(im, "n_frames", 1) != 1 or im.mode not in ("RGB", "RGBA", "P", "L", "LA"):
                raise ValueError("expected single eight-bit PNG")
            if source[24] > 8:
                raise ValueError("cannot preserve high-bit-depth source pixels in eight-bit crops")
            im.load()
            # Standardize to RGBA without filtering; preserve ICC metadata if available.
            raw = im.convert("RGBA")
            icc = im.info.get("icc_profile")
    except OSError as exc:
        raise ValueError("invalid contact sheet PNG") from exc
    crops, panels = {}, {}
    for index, role in enumerate(roles):
        y, x = divmod(index, 3)
        box = (ox+x*cw+border_px, oy+y*ch+border_px,
               ox+(x+1)*cw-border_px, oy+(y+1)*ch-border_px)
        crop = raw.crop(box)
        buf = BytesIO()
        crop.save(buf, format="PNG", compress_level=6, icc_profile=icc)
        data = buf.getvalue()
        crops[role] = data
        panels[role] = {"row": y, "column": x, "roi_xyxy": list(box),
                         "sha256": hashlib.sha256(data).hexdigest(), **_metrics(crop)}
    pose = [panels[role] for role in ("front", "profile", "back")]
    boxes = [row["visible_bbox_xyxy"] for row in pose]
    silhouette = {"roles": ["front", "profile", "back"], "measurable": all(boxes),
                  "mask_modes": [row["mask"] for row in pose], "dimensions_equal": True,
                  "semantic_pose_validated": False}
    if all(boxes):
        widths = [b[2]-b[0] for b in boxes]
        heights = [b[3]-b[1] for b in boxes]
        height_spread = _spread(heights, max(heights))
        anchor_spread = _spread([b[3] for b in boxes], pose[0]["size"][1])
        silhouette.update({"bbox_width_px": widths, "bbox_height_px": heights,
                           "height_spread_ppm": height_spread,
                           "width_spread_ppm": _spread(widths, max(widths)),
                           "baseline_spread_ppm": anchor_spread,
                           "fill_spread_ppm": _spread([row["visible_fill_ppm"] for row in pose], 1_000_000),
                           "scale_consistent": height_spread <= 250_000 and anchor_spread <= 200_000,
                           "scale_thresholds_ppm": {"height": 250_000, "baseline": 200_000}})
    return crops, {"schema": "mossrail.studio-concept-sheet-report/v1",
                   "source_size": [w,h], "source_sha256": hashlib.sha256(source).hexdigest(),
                   "cell_size": [cw,ch], "border_px": border_px,
                   "outer_trim_ltrb": [ox,oy,w-3*cw-ox,h-3*ch-oy],
                   "resampled": False, "panels": panels, "view_triplet": silhouette}
