"""Verified PNG transparency import and byte-exact compositing under a binary mask."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from struct import unpack_from

from asset_inventory import PRIVATE_NAMES, PRIVATE_SUFFIXES
from mossrail_document import Fault, Workspace, address

MAX_BYTES = 24 * 1024**2
MAX_PIXELS = 4 * 1024**2
PNG_IHDR = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"


def _require(ok, code, message):
    if not ok:
        raise Fault("MR_STUDIO_CONCEPT_REGION_" + code, message)


def _hash(raw):
    return sha256(raw).hexdigest()


def _load(ws, path, Image):
    parts = address(path)
    _require(Path(parts[-1]).suffix.lower() == ".png" and not any(
        part.casefold() in PRIVATE_NAMES or Path(part).suffix.lower() in PRIVATE_SUFFIXES
        for part in parts
    ), "PATH", "Expected a project-local PNG path.")
    raw, _ = ws.read(path, MAX_BYTES)
    return raw, _decode(raw, Image)


def _decode(raw, Image):
    _require(len(raw) >= 33 and raw[:16] == PNG_IHDR and raw[24] in (1, 2, 4, 8),
             "PNG", "Expected static PNG with samples no wider than 8 bits.")
    width, height = unpack_from(">II", raw, 16)
    _require(0 < width <= 4096 and 0 < height <= 4096 and width * height <= MAX_PIXELS,
             "LIMIT", "PNG dimensions exceed the concept region budget.")
    try:
        with Image.open(BytesIO(raw), formats=("PNG",)) as image:
            _require(image.size == (width, height) and not getattr(image, "is_animated", False)
                     and getattr(image, "n_frames", 1) == 1,
                     "PNG", "Animated or inconsistent PNG is unsupported.")
            image.verify()
        with Image.open(BytesIO(raw), formats=("PNG",)) as image:
            return image.convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise Fault("MR_STUDIO_CONCEPT_REGION_PNG", "Could not verify or decode PNG.") from exc


def _read(workspace, paths, Image):
    if isinstance(workspace, Workspace) or callable(getattr(workspace, "read", None)):
        return [_load(workspace, path, Image) for path in paths]
    root = Path(workspace)
    with Workspace(root, root / "build/engine", read_only=True) as ws:
        return [_load(ws, path, Image) for path in paths]


def _image():
    try:
        from PIL import Image
    except ImportError as exc:
        raise Fault("MR_STUDIO_CONCEPT_REGION_DEPENDENCY", "Pillow is required for PNG loading.") from exc
    return Image


def import_transparent(workspace, path):
    """Verify and return the original bytes, including original hidden RGB samples."""
    raw, img = _read(workspace, [path], _image())[0]
    pixels = img.tobytes()
    alpha = pixels[3::4]
    transparent = alpha.count(0)
    opaque = alpha.count(255)
    _require(opaque < len(alpha), "ALPHA", "No transparent or translucent pixels were observed.")
    return raw, {
        "schema": "mossrail.studio-concept-transparent/v1",
        "size": list(img.size), "png_sha256": _hash(raw), "rgba_sha256": _hash(pixels),
        "transparent_pixels": transparent, "translucent_pixels": len(alpha) - transparent - opaque,
        "opaque_pixels": opaque, "original_bytes_preserved": True,
    }


def composite(workspace, base_path, edit_path, mask_path):
    """Return recomposed PNG bytes and measured evidence; no files are written."""
    Image = _image()
    ((base_raw, base), (edit_raw, edit), (mask_raw, mask)) = _read(
        workspace, [base_path, edit_path, mask_path], Image
    )
    _require(base.size == edit.size == mask.size, "SIZE", "Base, edit and mask dimensions must match.")
    mask_rgba = mask.tobytes()
    select = mask_rgba[::4]
    _require(select.count(0) + select.count(255) == len(select) and
             select == mask_rgba[1::4] == mask_rgba[2::4] and mask_rgba[3::4].count(255) == len(select),
             "MASK", "Mask must be opaque and strictly black or white.")
    count = select.count(255)
    mask_l = Image.frombytes("L", base.size, select)
    output = Image.composite(edit, base, mask_l)
    # Verify the output PNG, not merely the pre-encoding image.
    buf = BytesIO()
    output.save(buf, format="PNG", compress_level=6)
    raw = buf.getvalue()
    _require(len(raw) <= MAX_BYTES, "LIMIT", "Output PNG exceeds the byte limit.")
    observed = _decode(raw, Image).tobytes()
    base_pixels, edit_pixels = base.tobytes(), edit.tobytes()
    changed = false_outside = false_inside = 0
    # Iterate decoded pixel quads, retaining hidden RGB under transparent pixels.
    for i, white in enumerate(select):
        j = 4 * i
        b, o = base_pixels[j:j+4], observed[j:j+4]
        if white:
            changed += o != b
            false_inside += o != edit_pixels[j:j+4]
        else:
            false_outside += o != b
    _require(not (false_outside or false_inside), "VERIFY", "Encoded composite violated the binary mask.")
    return raw, {
        "schema": "mossrail.studio-concept-regions/v1", "size": list(base.size),
        "input_sha256": {"base": _hash(base_raw), "edit": _hash(edit_raw), "mask": _hash(mask_raw)},
        "png_sha256": _hash(raw), "rgba_sha256": _hash(observed),
        "masked_pixels": count, "unmasked_pixels": len(select) - count,
        "changed_pixels": changed, "unmasked_changed_pixels": false_outside,
        "masked_mismatched_pixels": false_inside,
        "unmasked_rgba_preserved": True, "masked_rgba_exact": True,
    }
