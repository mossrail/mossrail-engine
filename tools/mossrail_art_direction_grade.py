"""Deterministic RGB-grade pass over existing native-resolution PNG frames."""
import hashlib
from io import BytesIO
import os
from pathlib import Path
import tempfile

from PIL import Image

from mossrail_document import fail

PPM = 1_000_000
MAX_PIXELS = 4_194_304
MAX_BYTES = 32 * 1024 * 1024


def require(condition, message):
    if not condition:
        fail("MR_ART_DIRECTION_SCHEMA", message)


def integer(value, limit):
    return type(value) is int and 0 <= value <= limit


def clamp(value):
    return max(0, min(255, value))


def apply(frame_path, rules):
    """Grade the staged frame only and report changes against its original bytes."""
    require(type(rules) is dict and rules.keys() ==
            {"light_rgb", "light_strength_ppm", "saturation_pct", "contrast_pct"},
            "Expected light RGB, light strength, saturation and contrast.")
    rgb, strength = rules["light_rgb"], rules["light_strength_ppm"]
    saturation, contrast = rules["saturation_pct"], rules["contrast_pct"]
    require(type(rgb) is list and len(rgb) == 3 and all(integer(c, 255) for c in rgb)
            and integer(strength, PPM) and integer(saturation, 200) and integer(contrast, 200),
            "RGB, strength, saturation or contrast outside its integer bounds.")
    path = Path(frame_path)
    with path.open("rb") as source:
        before = source.read(MAX_BYTES + 1)
    require(len(before) <= MAX_BYTES, "PNG exceeds the staging byte limit.")
    with Image.open(BytesIO(before), formats=["PNG"]) as source:
        width, height = source.size
        require(width * height <= MAX_PIXELS and getattr(source, "n_frames", 1) == 1,
                "Expected one PNG frame inside the native pixel budget.")
        image = source.convert("RGBA")

    gains = [255 * PPM + strength * (c - 255) for c in rgb]
    changed = 0
    after = before
    if gains != [255 * PPM] * 3 or saturation != 100 or contrast != 100:
        values = bytearray(image.tobytes())
        for pos in range(0, len(values), 4):
            original = values[pos:pos + 3]
            if values[pos + 3] == 0:
                continue
            r, g, b = [v * gain // (255 * PPM) for v, gain in zip(original, gains)]
            luma = (299 * r + 587 * g + 114 * b) // 1000
            saturated = [clamp(luma + (c - luma) * saturation // 100) for c in (r, g, b)]
            adjusted = bytes(clamp(128 + (c - 128) * contrast // 100) for c in saturated)
            if adjusted != original:
                changed += 1
                values[pos:pos + 3] = adjusted
        if changed:
            output = BytesIO()
            Image.frombytes("RGBA", (width, height), bytes(values)).save(output, format="PNG")
            after = output.getvalue()
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".grade-", delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(after)
                os.replace(temporary, path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
    return {"before_sha256": hashlib.sha256(before).hexdigest(),
            "after_sha256": hashlib.sha256(after).hexdigest(),
            "changed_pixels": changed, "width": width, "height": height}
