"""Apply exact palette material rules only to an in-memory staged scene."""
import base64
import hashlib
import io
import re
import unicodedata

from mossrail_art_check import MAX_BYTES_TOTAL, MAX_FILE, MAX_PIXELS, MAX_PIXELS_TOTAL, PREFIX
from mossrail_document import Fault

SCHEMA = "MR_ART_DIRECTION_SCHEMA"
REFERENCE = "MR_ART_DIRECTION_REFERENCE"
MAX_RULES = 16
MAX_SWATCHES = 64
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
RGB = re.compile(r"#[0-9A-Fa-f]{6}")


def need(ok, code, message):
    if not ok:
        raise Fault(code, message)


def rules(raw):
    need(type(raw) is list and len(raw) <= MAX_RULES, SCHEMA, "Expected 0–16 material rules.")
    seen = set()
    for entry in raw:
        need(type(entry) is dict and entry.keys() == {"sprite", "role", "swatches"},
             SCHEMA, "Material rule fields must be sprite, role and swatches.")
        sprite, role, swatches = entry["sprite"], entry["role"], entry["swatches"]
        need(type(sprite) is str and 1 <= len(sprite) <= 96
             and all(unicodedata.category(c) not in {"Cc","Cs","Cf"} for c in sprite)
             and type(role) is str and ID.fullmatch(role),
             SCHEMA, "Invalid sprite name or material role identifier.")
        need(sprite not in seen, SCHEMA, "A sprite can have only one material rule.")
        seen.add(sprite)
        need(type(swatches) is dict and 1 <= len(swatches) <= MAX_SWATCHES,
             SCHEMA, "Expected 1–64 material swatches.")
        normalized = {}
        for source, target in swatches.items():
            need(all(type(value) is str and RGB.fullmatch(value) for value in (source, target)),
                 SCHEMA, "Material swatches must be exact #RRGGBB colors.")
            key = bytes.fromhex(source[1:])
            need(key not in normalized, SCHEMA, "Duplicate source color in material swatches.")
            normalized[key] = bytes.fromhex(target[1:])
        yield sprite, role, normalized


def apply(scene, raw):
    """Apply exact matches without resampling; return measured per-rule observations."""
    planned = list(rules(raw))
    if not planned:
        return []
    try:
        from PIL import Image
    except ImportError:
        raise Fault(REFERENCE, "Pillow is required to stage PNG material changes.") from None

    visual = scene.get("visual") if type(scene) is dict else None
    sprites = visual.get("sprites") if type(visual) is dict else None
    need(type(sprites) is dict, REFERENCE, "Scene has no PNG sprite declarations.")
    reports, updates = [], []
    pixels_total = bytes_total = output_bytes_total = 0
    for name, role, swatches in planned:
        sprite = sprites.get(name)
        url = sprite.get("data") if type(sprite) is dict else None
        need(type(url) is str and url.startswith(PREFIX)
             and len(url) <= len(PREFIX) + 4 * ((MAX_FILE + 2) // 3),
             REFERENCE, "Expected a bounded inline PNG in the referenced sprite.")
        try:
            content = base64.b64decode(url[len(PREFIX):], validate=True)
            bytes_total += len(content)
            need(len(content) <= MAX_FILE and bytes_total <= MAX_BYTES_TOTAL, REFERENCE,
                 "Material PNG inputs exceed the byte budget.")
            with Image.open(io.BytesIO(content), formats=("PNG",)) as image:
                width, height = image.size
                pixels_total += width * height
                need(width > 0 and height > 0 and width * height <= MAX_PIXELS
                     and pixels_total <= MAX_PIXELS_TOTAL and image.n_frames == 1,
                     REFERENCE, "Material PNG inputs must be single images within the pixel budget.")
                image.verify()
            with Image.open(io.BytesIO(content), formats=("PNG",)) as image:
                source = image.convert("RGBA").tobytes()
        except (ValueError, OSError, SyntaxError, Image.DecompressionBombError):
            raise Fault(REFERENCE, "Invalid material PNG input.") from None

        result = bytearray(source)
        counts = {color: 0 for color in swatches}
        visible = changed = 0
        for offset in range(0, len(source), 4):
            if source[offset + 3] == 0:
                continue
            visible += 1
            original = source[offset:offset+3]
            target = swatches.get(original)
            if target is not None:
                counts[original] += 1
                if original != target:
                    result[offset:offset+3] = target
                    changed += 1

        output_size = len(content)
        if changed:
            output = io.BytesIO()
            Image.frombytes("RGBA", (width, height), bytes(result)).save(output, format="PNG")
            encoded = output.getvalue()
            output_size = len(encoded)
            need(output_size <= MAX_FILE, REFERENCE, "Staged material PNG exceeds the byte budget.")
            updates.append((sprite, PREFIX + base64.b64encode(encoded).decode("ascii")))
        output_bytes_total += output_size
        need(output_bytes_total <= MAX_BYTES_TOTAL, REFERENCE, "Staged material PNGs exceed the byte budget.")
        reports.append({
            "sprite": name, "role": role, "size": [width, height],
            "visible_pixels": visible, "matched_pixels": sum(counts.values()), "changed_pixels": changed,
            "matched_swatches": {"#" + color.hex().upper(): count
                                 for color, count in sorted(counts.items()) if count},
            "source_rgba_sha256": hashlib.sha256(source).hexdigest(),
            "result_rgba_sha256": hashlib.sha256(result).hexdigest(),
        })

    for sprite, url in updates:
        sprite["data"] = url
    return reports
