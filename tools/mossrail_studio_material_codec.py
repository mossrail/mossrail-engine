"""Bounded platform texture distribution; these codecs do not compress GPU memory."""

import hashlib
import io
import math
import warnings

from PIL import Image, ImageChops, features

from mossrail_document import Fault, fail

LIMIT_BYTES = 16 * 1024 * 1024
LIMIT_PIXELS = 4_194_304
LIMIT_EDGE = 4096
PLATFORMS = frozenset(("desktop", "web", "android"))
ROLES = frozenset(("albedo", "normal", "roughness", "metallic", "ao", "emissive",
                   "height", "mask", "specular"))


def _need(ok, message):
    if not ok:
        fail("MR_STUDIO_MATERIAL_CODEC", message)


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _decode(raw, expected):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw), formats=[expected]) as image:
                w, h = image.size
                _need(image.format == expected and 1 <= w <= LIMIT_EDGE and 1 <= h <= LIMIT_EDGE
                      and w * h <= LIMIT_PIXELS and getattr(image, "n_frames", 1) == 1
                      and not getattr(image, "is_animated", False),
                      "Texture must be one bounded nonanimated image.")
                info = dict(image.info)
                rgba = image.convert("RGBA")
        return rgba, info
    except Fault:
        raise
    except Exception:
        fail("MR_STUDIO_MATERIAL_CODEC", "Texture decoder rejected the supplied bytes.")


def _rgb_metrics(reference, actual):
    reference_rgb, actual_rgb = reference.convert("RGB"), actual.convert("RGB")
    difference = ImageChops.difference(reference_rgb, actual_rgb)
    histogram = difference.histogram()
    peak = max((i % 256 for i, n in enumerate(histogram) if n), default=0)
    samples = reference.width * reference.height * 3
    square_error_sum = sum((i % 256)**2 * n for i, n in enumerate(histogram))
    source_energy = missing_energy = 0
    w, h = reference.size
    # Positive loss of local absolute contrast; sharpening elsewhere does
    # not cancel attenuation of the source edges. Compute both axes.
    def gradients(rgb, first, second):
        return ImageChops.difference(rgb.crop(first), rgb.crop(second))
    for first, second in (
        ((0, 0, w - 1, h), (1, 0, w, h)),
        ((0, 0, w, h - 1), (0, 1, w, h)),
    ):
        if first[2] == 0 or first[3] == 0:
            continue
        source = gradients(reference_rgb, first, second)
        output = gradients(actual_rgb, first, second)
        source_energy += sum((i % 256) * n for i, n in enumerate(source.histogram()))
        missing = ImageChops.subtract(source, output)
        missing_energy += sum((i % 256) * n for i, n in enumerate(missing.histogram()))
    detail_loss = ((missing_energy * 1_000_000 + source_energy - 1) // source_energy
                   if source_energy else 0)
    alpha_exact = ImageChops.difference(reference.getchannel("A"), actual.getchannel("A")).getbbox() is None
    return {"rgb_rmse": math.sqrt(square_error_sum / samples), "max_rgb_error": peak,
            "detail_loss_ppm": detail_loss, "source_edge_energy": source_energy,
            "lost_edge_energy": missing_energy, "alpha_exact": alpha_exact,
            "rgba_exact": peak == 0 and alpha_exact}


def _webp(reference, icc, lossless, quality):
    if not features.check("webp"):
        return None
    params = {"lossless": lossless, "quality": quality, "method": 4, "exact": True}
    if icc is not None:
        params["icc_profile"] = icc
    try:
        out = io.BytesIO()
        reference.save(out, format="WEBP", **params)
    except (OSError, ValueError):
        return None
    result = out.getvalue()
    return result if len(result) <= LIMIT_BYTES else None


def encode_texture(raw, platform, role, *, max_rmse=3.0, max_error=24,
                   max_detail_loss_ppm=100_000):
    """Return (encoded bytes, receipt) for one source PNG.

    Compare 8-bit decoded sample values without any resampling, preserve alpha,
    and require a byte-equivalent decoded RGBA for lossless profiles. Lossy
    Android albedo additionally has aggregate and per-channel RGB error limits
    plus a conservative first-difference contrast loss limit. Prefer verified
    WebP only when it is smaller; preserve existing PNG color intent on fallback.
    """
    _need(type(raw) is bytes and 1 <= len(raw) <= LIMIT_BYTES,
          "Expected nonempty PNG bytes within the texture input limit.")
    _need(type(platform) is str and platform in PLATFORMS and type(role) is str and role in ROLES,
          "Unrecognized texture platform or map role.")
    _need(type(max_rmse) in (float, int) and 0 <= max_rmse <= 255
          and type(max_error) is int and 0 <= max_error <= 255
          and type(max_detail_loss_ppm) is int and 0 <= max_detail_loss_ppm <= 1_000_000,
          "Invalid texture distortion budget.")
    _need(len(raw) >= 33 and raw[:8] == b"\x89PNG\r\n\x1a\n" and raw[12:16] == b"IHDR",
          "Expected a normal PNG IHDR.")
    bit_depth = raw[24]
    reference, info = _decode(raw, "PNG")
    icc = info.get("icc_profile")
    # These PNG tags have no identical container representation in WebP.
    # If present, retain the PNG unless its complete color intent is known.
    has_png_color_tags = any(key in info for key in ("gamma", "chromaticity", "srgb", "cicp"))
    attempts = []
    output, actual, codec, profile = raw, reference, "png", "png-source"
    fallback = None
    modes = ([(False, quality) for quality in (84, 92, 100)]
             if platform == "android" and role == "albedo" else [])
    if platform != "desktop":
        modes.append((True, 100))
    if modes and bit_depth > 8:
        fallback = "png_high_bit_depth"
    elif modes and has_png_color_tags:
        fallback = "png_color_metadata"
    elif modes:
        accepted = False
        for lossless, quality in modes:
            label = "webp-lossless" if lossless else "webp-lossy"
            encoded = _webp(reference, icc, lossless, quality)
            if encoded is None:
                attempts.append({"profile": label, "quality": quality, "reason": "encoder_unavailable"})
                continue
            if len(encoded) >= len(raw):
                attempts.append({"profile": label, "quality": quality, "bytes": len(encoded),
                                 "reason": "not_smaller"})
                continue
            candidate, output_info = _decode(encoded, "WEBP")
            if candidate.size != reference.size or output_info.get("icc_profile") != icc:
                attempts.append({"profile": label, "quality": quality, "bytes": len(encoded),
                                 "reason": "image_metadata"})
                continue
            metrics = _rgb_metrics(reference, candidate)
            valid = metrics["rgba_exact"] if lossless else (
                metrics["alpha_exact"] and metrics["rgb_rmse"] <= max_rmse
                and metrics["max_rgb_error"] <= max_error
                and metrics["detail_loss_ppm"] <= max_detail_loss_ppm)
            attempts.append({"profile": label, "quality": quality, "bytes": len(encoded),
                             "reason": "accepted" if valid else "distortion_budget", "metrics": metrics})
            if valid:
                output, actual, codec, profile = encoded, candidate, "webp", label
                if lossless and platform == "android" and role == "albedo":
                    fallback = "lossy_not_selected"
                accepted = True
                break
        if not accepted:
            fallback = "webp_not_selected"
    alpha_min, alpha_max = reference.getchannel("A").getextrema()
    return output, {
        "platform": platform, "role": role, "format": codec, "extension": "." + codec,
        "profile": profile, "fallback": fallback, "width": actual.width, "height": actual.height,
        "source_sha256": _sha(raw), "output_sha256": _sha(output),
        "decoded_rgba_sha256": _sha(actual.tobytes()), "bytes": len(output), "source_bytes": len(raw),
        "icc_sha256": _sha(icc) if icc is not None else None,
        "alpha": {"min": alpha_min, "max": alpha_max},
        "sample_space": "decoded-8bit-rgba-code-values", "source_bit_depth": bit_depth,
        "gpu_block_compressed": False,
        "budgets": {"max_rmse": max_rmse, "max_error": max_error,
                    "max_detail_loss_ppm": max_detail_loss_ppm},
        "metrics": _rgb_metrics(reference, actual), "attempts": attempts,
    }
