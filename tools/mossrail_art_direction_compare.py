"""Compare a pinned PNG reference and a rendered PNG in exact native RGBA."""
import io
import re
import warnings

from mossrail_document import Fault, sha

MAX_FILE = 16 * 1024 * 1024
MAX_PIXELS = 4 * 1024 * 1024
PPM = 1_000_000
PIN = re.compile(r"[0-9a-f]{64}\Z")
SCHEMA = "MR_ART_DIRECTION_SCHEMA"
REFERENCE = "MR_ART_DIRECTION_REFERENCE"


def _read(workspace, path):
    try:
        raw, _ = workspace.read(path, MAX_FILE)
    except (Fault, OSError, ValueError):
        raise Fault(REFERENCE, "Expected a readable workspace PNG of at most 16 MiB.") from None
    return raw


def _decode(raw, Image):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as head:
                w, h = head.size
                if not 1 <= w * h <= MAX_PIXELS or head.is_animated:
                    raise ValueError
                head.verify()
            with Image.open(io.BytesIO(raw), formats=["PNG"]) as rgba:
                return rgba.convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise Fault(REFERENCE, "Expected a valid, static PNG within the 4 Mi-pixel budget.") from None


def compare(workspace, reference, candidate_path, max_diff_ppm, *, candidate_workspace=None):
    """Return native comparison stats; mismatch never rescales either image."""
    if (type(reference) is not dict or reference.keys() != {"path", "sha256"}
            or type(reference["path"]) is not str or type(reference["sha256"]) is not str
            or not PIN.fullmatch(reference["sha256"]) or type(candidate_path) is not str
            or type(max_diff_ppm) is not int or not 0 <= max_diff_ppm <= PPM):
        raise Fault(SCHEMA, "Expected a pinned reference, candidate PNG path and integer diff budget in ppm.")

    reference_raw = _read(workspace, reference["path"])
    digest = sha(reference_raw)
    if digest != reference["sha256"]:
        raise Fault(REFERENCE, "Art direction reference bytes do not match their SHA-256 pin.")
    candidate_raw = _read(candidate_workspace if candidate_workspace is not None else workspace, candidate_path)
    try:
        from PIL import Image, ImageChops
    except ImportError:
        raise Fault(REFERENCE, "Pillow is required for native PNG comparison.") from None

    with _decode(reference_raw, Image) as reference_image, _decode(candidate_raw, Image) as candidate_image:
        base = {
            "reference": {"path": reference["path"], "sha256": digest, "size": list(reference_image.size)},
            "candidate": {"path": candidate_path, "sha256": sha(candidate_raw), "size": list(candidate_image.size)},
            "max_diff_ppm": max_diff_ppm,
        }
        if reference_image.size != candidate_image.size:
            return {**base, "changed_pixels": None, "diff_ppm": None, "bbox": None,
                    "passed": False, "reason": "dimensions_mismatch"}
        # Combining the four byte-difference channels into one mask avoids
        # alpha-only bbox semantics and includes RGB behind transparent pixels.
        with ImageChops.difference(reference_image, candidate_image) as delta:
            red, green, blue, alpha = delta.split()
            with red, green, blue, alpha:
                with ImageChops.lighter(red, green) as rg, ImageChops.lighter(blue, alpha) as ba:
                    with ImageChops.lighter(rg, ba) as mask:
                        bbox = mask.getbbox()
                        w, h = reference_image.size
                        pixels = w * h
                        changed = pixels - mask.histogram()[0]
        denom = pixels
        ppm_ceiling = (changed * PPM + denom - 1) // denom
        passed = changed * PPM <= max_diff_ppm * denom
        return {**base, "changed_pixels": changed, "diff_ppm": ppm_ceiling,
                "bbox": list(bbox) if bbox is not None else None,
                "passed": passed, "reason": None if passed else "over_budget"}
