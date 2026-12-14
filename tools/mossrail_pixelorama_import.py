"""Read Pixelorama's exported PNG + optional --json sidecar, never a .pxo.

Reference: https://pixelorama.org/user_manual/cli/
Grid and frame timing follow v1.2.4 src/Autoload/Export.gd and
src/Classes/Frame.gd. A native --json sidecar is project metadata, not a list
of rectangles; only its bounded, relevant primitive settings are consumed.
"""
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
from math import isfinite
from pathlib import Path
import re

from mossrail_document import Fault, Workspace, address, decode
from mossrail_import_boundary import MAX_SOURCE_BYTES, typed_envelope
from mossrail_render2d_atlas import atlas, MAX_IMAGE_PIXELS

SCHEMA = "mossrail.pixelorama-import/v1"
MAX_FRAMES = 256
_ID = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9_.-]{0,56}")
_PIN = re.compile(r"[0-9a-f]{64}")
_VERSION = re.compile(r"v?[0-9]+\.[0-9]+(?:\.[0-9]+)?(?:[-+.][A-Za-z0-9.-]+)?")


def _need(ok, code="SCHEMA", message="Invalid Pixelorama exchange declaration or metadata."):
    if not ok:
        raise Fault("MR_PIXELORAMA_" + code, message)


def _integer(n, low, high):
    # ExportProfile serializes scalar Godot properties with var_to_str. Do
    # not use a Godot expression parser, eval, or the sidecar's filename hints.
    if type(n) is str and re.fullmatch(r"[0-9]{1,5}", n):
        n = int(n)
    _need(type(n) is int and low <= n <= high, "PROFILE")
    return n


def _layout(doc, ident):
    _need(type(doc) is dict)
    version = doc.get("pixelorama_version")
    _need(type(version) is str and len(version) <= 40 and _VERSION.fullmatch(version))
    width = _integer(doc.get("size_x"), 1, 4096)
    height = _integer(doc.get("size_y"), 1, 4096)
    fps, source, profile = (doc.get(k) for k in ("fps", "frames", "export_profile"))
    _need(type(fps) in (float, int) and 1 <= fps <= 240)
    _need(type(source) is list and 1 <= len(source) <= MAX_FRAMES and type(profile) is dict)
    _need(_integer(profile.get("current_tab"), 1, 1) == 1 and
          _integer(profile.get("file_format"), 0, 0) == 0 and
          _integer(profile.get("resize"), 100, 100) == 100 and
          _integer(profile.get("frame_current_tag"), 0, 0) == 0 and
          _integer(profile.get("repeat_count"), 0, 0) == 0, "PROFILE")
    split = profile.get("split_layers")
    _need(split is False or type(split) is str and split == "false", "PROFILE",
          "Layer-split Pixelorama sheets are not supported.")
    orientation = _integer(profile.get("orientation"), 0, 1)
    lines = _integer(profile.get("lines_count"), 1, MAX_FRAMES)
    direction = _integer(profile.get("direction"), 0, 2)
    durations = []
    for frame in source:
        d = frame.get("duration") if type(frame) is dict else None
        _need(type(d) in (int, float) and 0 < d <= 14400 and isfinite(d), "TIMING")
        ms = int((Decimal(str(d)) * 1000 / Decimal(str(fps))).to_integral_value(rounding=ROUND_HALF_UP))
        _need(1 <= ms <= 60000, "TIMING")
        durations.append(ms)
    order = list(range(len(source)))
    if direction == 1:
        order.reverse()
    elif direction == 2:
        order.extend(order[-2:0:-1])
    count = _integer(profile.get("number_of_frames"), 1, MAX_FRAMES)
    _need(len(order) == count, "PROFILE", "Pixelorama frame count does not match its timeline.")
    other = (count + lines - 1) // lines
    columns, rows = (other, lines) if orientation == 0 else (lines, other)
    size = (columns * width, rows * height)
    _need(max(size) <= 4096 and size[0] * size[1] <= MAX_IMAGE_PIXELS, "LIMIT")
    frames = []
    for index, source_index in enumerate(order):
        x, y = (index // rows, index % rows) if orientation == 0 else (index % columns, index // columns)
        frames.append({"id": f"{ident}-{index + 1:03d}", "rect": [x * width, y * height, width, height],
                       "source_frame": source_index + 1, "duration_ms": durations[source_index]})
    return version, size, frames


def load(root, spec):
    """Return (native-scale RGBA images, serializable atlas + verification report)."""
    if not isinstance(root, Workspace):
        with Workspace(root, Path(root) / "build/engine", read_only=True) as ws:
            return load(ws, spec)
    _need(type(spec) is dict and {"png"} <= spec.keys() <=
          {"png", "metadata", "id", "png_sha256", "metadata_sha256"})
    png, meta = spec["png"], spec.get("metadata")
    ident = spec.get("id", "pixelorama")
    _need(type(ident) is str and _ID.fullmatch(ident))
    _need(type(png) is str and png.lower().endswith(".png"))
    address(png)
    _need("metadata" not in spec or type(meta) is str and meta.lower().endswith(".json"))
    for key in ("png_sha256", "metadata_sha256"):
        _need(key not in spec or type(spec[key]) is str and _PIN.fullmatch(spec[key]))
    _need(meta is not None or "metadata_sha256" not in spec)

    source = {"path": png}
    if "png_sha256" in spec:
        source["sha256"] = spec["png_sha256"]
    meta_info = None
    if meta is None:
        atlas_document = {"sprites": {ident: source}}
        frames, expected = [], None
    else:
        address(meta)
        raw, _ = root.read(meta, MAX_SOURCE_BYTES)
        digest = sha256(raw).hexdigest()
        _need("metadata_sha256" not in spec or digest == spec["metadata_sha256"], "PIN")
        try:
            typed_envelope(raw, "json")
        except ValueError:
            raise Fault("MR_PIXELORAMA_FORMAT", "Invalid or oversized Pixelorama JSON.") from None
        version, expected, frames = _layout(decode(raw), ident)
        source["sprites"] = {frame["id"]: frame["rect"] for frame in frames}
        atlas_document = {"sheets": {ident: source}}
        meta_info = {"path": meta, "sha256": digest, "declared_pixelorama_version": version}

    try:
        images, stats = atlas(atlas_document, root)
    except ImportError:
        raise Fault("MR_PIXELORAMA_DEPENDENCY", "Pillow is required for the RGBA atlas.") from None
    loaded = stats["sources"][0]
    size = loaded["width"], loaded["height"]
    _need(expected is None or expected == size, "DIMENSIONS",
          "PNG dimensions do not match the Pixelorama export layout.")
    source["sha256"] = loaded["sha256"]
    if not frames:
        frames = [{"id": ident, "rect": [0, 0, *size], "source_frame": None, "duration_ms": None}]
    for frame in frames:
        frame["rgba_sha256"] = sha256(images[frame["id"]].tobytes()).hexdigest()
    source_info = {"path": png, "sha256": loaded["sha256"], "width": size[0], "height": size[1]}
    return images, {"schema": SCHEMA, "mode": "spritesheet" if meta else "static-png",
                    "source": source_info, "metadata": meta_info, "frames": frames,
                    "atlas": atlas_document, "stats": stats,
                    "scope": "read-only-exports-not-pxo-or-provenance-authentication"}


def run(root, spec):
    return load(root, spec)[1]
