#!/usr/bin/env python3
"""Wrap a local PNG as a single editable Pixelorama layer and verify a native round trip."""
import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image
from asset_inventory import InventoryError, descend, file_fd, project_root, relparts
from mossrail_document import Fault, decode, write_new

MAX_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 2 * 1024 * 1024
CODE = "MR_PIXELORAMA_EDITABLE"


def need(condition, message):
    if not condition:
        raise Fault(CODE, message)


def local_png(root, path):
    parts = relparts(path)
    need(parts[-1].lower().endswith(".png"), "Expected a local PNG source.")
    with descend(root, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (fd, info):
        need(8 <= info.st_size <= MAX_BYTES, "PNG exceeds the local byte budget.")
        with os.fdopen(os.dup(fd), "rb") as src:
            raw = src.read(info.st_size + 1)
        need(len(raw) == info.st_size, "PNG changed while reading.")
    need(raw.startswith(b"\x89PNG\r\n\x1a\n"), "Expected a PNG signature.")
    return raw


def pixels(data):
    with Image.open(io.BytesIO(data), formats=["PNG"]) as source:
        need(1 <= source.width * source.height <= MAX_PIXELS and getattr(source, "n_frames", 1) == 1,
             "Expected a bounded single-image source.")
        image = source.convert("RGBA")
    return image, image.tobytes()


def invoke(binary, scratch, env, source, output):
    try:
        process = subprocess.run([str(binary), "--headless", "--quit", "--", "--size", "--framecount",
                                  "--export", "--spritesheet", "--json", "--output", str(output), str(source)],
                                 cwd=scratch, env=env, stdin=subprocess.DEVNULL, capture_output=True,
                                 timeout=50, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Fault(CODE, "Trusted Pixelorama did not finish the local command.") from exc
    need(process.returncode == 0 and b"Pixelorama v" in process.stdout and output.is_file(),
         "Native Pixelorama PNG export failed.")
    return sum(b"ERROR:" in line for line in process.stderr.splitlines())


def write_project(meta, raw_png, rgba):
    result = io.BytesIO()
    with zipfile.ZipFile(result, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as pxo:
        for name, data in [
            ("data.json", json.dumps(meta, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")),
            ("mimetype", b"application/x-pixelorama"),
            ("preview.png", raw_png),
            ("image_data/frames/1/layer_1", rgba),
        ]:
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o100644 << 16
            pxo.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return result.getvalue()


def convert(workspace, pixelorama, source, out, layer=None):
    binary = Path(pixelorama)
    need(binary.is_absolute() and binary.is_file() and os.access(binary, os.X_OK),
         "Pass an absolute path to your trusted local Pixelorama executable.")
    target = relparts(out)
    need(target[-1].endswith(".pxo"), "Choose a new .pxo file in an existing local directory.")
    label = Path(source).stem if layer is None else layer
    need(type(label) is str and 1 <= len(label) <= 80 and label.isprintable(), "Invalid editable layer name.")
    with project_root(workspace) as root:
        with descend(root, target[:-1]) as folder:
            try:
                os.stat(target[-1], dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise Fault(CODE, "The editable .pxo destination already exists.")
        raw = local_png(root, source)
        image, rgba = pixels(raw)
        with tempfile.TemporaryDirectory(prefix="mr-pixelorama-editable-") as directory:
            scratch = Path(directory)
            for sub in ("config", "data", "cache"):
                (scratch / sub).mkdir()
            env = {"HOME": str(scratch), "PATH": os.defpath, "LC_ALL": "C.UTF-8",
                   **{f"XDG_{s.upper()}_HOME": str(scratch / s) for s in ("config", "data", "cache")}}
            staged_source = scratch / "source.png"
            staged_source.write_bytes(raw)
            diagnostics = invoke(binary, scratch, env, staged_source, scratch / "source-preview.png")
            meta_path = scratch / "source.png.json"
            need(meta_path.is_file() and meta_path.stat().st_size <= 128 * 1024,
                 "Native project descriptor is missing or outside bounds.")
            meta = decode(meta_path.read_bytes())
            need(type(meta) is dict and meta.get("pxo_version") == 8 and meta.get("color_mode") == 5
                 and (meta.get("size_x"), meta.get("size_y")) == image.size
                 and len(meta.get("frames", [])) == len(meta.get("layers", [])) == 1
                 and len(meta["frames"][0].get("cels", [])) == 1 and meta["layers"][0].get("type") == 0
                 and meta["layers"][0].get("locked") is False,
                 "Pixelorama did not produce a known single editable RGBA pixel layer.")
            meta.pop("export_profile", None)  # local paths and incidental settings are not project data
            meta["layers"][0]["name"] = label
            version = meta.get("pixelorama_version")
            contents = write_project(meta, raw, rgba)
            staged_pxo = scratch / "editable.pxo"
            staged_pxo.write_bytes(contents)
            render = scratch / "native-roundtrip.png"
            diagnostics += invoke(binary, scratch, env, staged_pxo, render)
            verified = decode((scratch / "editable.json").read_bytes())
            need(len(verified["layers"]) == len(verified["frames"]) == 1
                 and verified["layers"][0]["name"] == label and not verified["layers"][0]["locked"],
                 "Native reopen did not recover the exact editable layer.")
            reread, roundtrip = pixels(render.read_bytes())
            need(reread.size == image.size, "Native reopen changed the source dimensions.")
            hidden = 0
            for offset in range(0, len(rgba), 4):
                a, b = rgba[offset:offset+4], roundtrip[offset:offset+4]
                if a != b:
                    need(a[3] == b[3] == 0, "Native reopen changed one or more visible RGBA pixels.")
                    hidden += 1
        with descend(root, target[:-1]) as folder:
            write_new(folder, target[-1], contents, mode=0o644)
    return {"schema": "mossrail.pixelorama-editable/v1", "pixelorama_version": version, "source": source,
            "source_sha256": sha256(raw).hexdigest(), "output": out, "sha256": sha256(contents).hexdigest(),
            "size": list(image.size), "frames": 1, "layers": [label], "native_reopened": True,
            "visible_rgba_equal": True, "hidden_rgb_changed_on_native_export": hidden,
            "native_startup_diagnostics": diagnostics}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("workspace", "pixelorama", "source", "out"):
        p.add_argument("--"+name, required=True)
    p.add_argument("--layer")
    args = p.parse_args()
    try:
        report = convert(**vars(args))
    except (Fault, InventoryError, OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        detail = exc.data if isinstance(exc, Fault) else {"code": CODE, "message":
                 "Cannot read verified local inputs or write a new editable project."}
        print(json.dumps({"diagnostics": [detail]}), file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
