#!/usr/bin/env python3
"""Rebuild a pinned portable game with reviewed local translations and media."""
import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import struct
import sys

import package_accessibility as base

from asset_inventory import InventoryError, descend, project_root
from mossrail_document import Fault, decode, write_new
from scene_dependencies import ref_path

HERE = Path(__file__).resolve().parent
MAX_CATALOG = 256 * 1024
MAX_MEDIA = 8 * 1024 * 1024
MAX_REFS = 128
TAG = re.compile(r"[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8}){0,7}\Z", re.ASCII)
KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,95}\Z", re.ASCII)
CATEGORY = {"zero", "one", "two", "few", "many", "other"}
MIMES = {".png": "image/png", ".wav": "audio/wav", ".webm": "video/webm"}
MODULES = ("localization-media.js", "localization-live.js", "localization-boot.js")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bounded_text(text):
    return type(text) is str and len(text) <= 4096 and all(
        ord(c) >= 32 and ord(c) != 127 and not 0xd800 <= ord(c) <= 0xdfff or c in "\n\t"
        for c in text)


def catalog(document):
    need(type(document) is dict and document.keys() == {"version", "fallback", "locales", "assets"}
         and type(document["version"]) is int and document["version"] == 1,
         "Expected the exact localization catalog v1 shape.")
    locales = document["locales"]
    assets = document["assets"]
    fallback = document["fallback"]
    need(type(locales) is dict and 1 <= len(locales) <= 32 and type(assets) is dict
         and type(fallback) is str and TAG.fullmatch(fallback),
         "Invalid localization locales or fallback.")
    normalized = set()
    for name, entries in locales.items():
        folded = name.casefold()
        need(TAG.fullmatch(name) and folded != "en-xa" and folded not in normalized
             and type(entries) is dict and len(entries) <= 1024,
             "Invalid or repeated locale code or message table.")
        normalized.add(folded)
        for key, value in entries.items():
            need(KEY.fullmatch(key) and (bounded_text(value) or
                 type(value) is dict and value.keys() <= CATEGORY and "other" in value
                 and all(bounded_text(form) for form in value.values())),
                 "Invalid localized message or plural forms.")
    need(fallback.casefold() in normalized, "Unknown fallback locale.")
    seen = set()
    references = set()
    for name, entries in assets.items():
        folded = name.casefold()
        need(folded in normalized and folded not in seen and type(entries) is dict
             and len(entries) <= MAX_REFS, "Invalid localized asset dictionary.")
        seen.add(folded)
        for key, value in entries.items():
            need(KEY.fullmatch(key) and type(value) is str and 0 < len(value) <= 512 and
                 not any(c in value for c in ("%", "?", "#", "\\", ":")),
                 "Invalid localized asset reference.")
            parts = ref_path(value)
            need(len(parts) <= 12 and Path(parts[-1]).suffix.casefold() in MIMES,
                 "Only local PNG, PCM WAV and WebM assets are permitted.")
            references.add(value)
    need(len(references) <= MAX_REFS, "Too many distinct localized media files.")
    return sorted(references)


def pcm_wav(raw):
    if len(raw) < 44 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        return False
    if struct.unpack_from("<I", raw, 4)[0] != len(raw) - 8:
        return False
    fmt = data = None
    pos = 12
    for _ in range(128):
        if pos == len(raw):
            return fmt is not None and data is not None and data > 0 and data % fmt == 0
        if pos + 8 > len(raw):
            return False
        key = raw[pos:pos+4]
        size = struct.unpack_from("<I", raw, pos + 4)[0]
        beg = pos + 8
        pos = beg + size + (size % 2)
        if pos > len(raw):
            return False
        if key == b"fmt ":
            if fmt is not None or size not in (16, 18):
                return False
            code, channels, rate, bitrate, stride, bits = struct.unpack_from("<HHIIHH", raw, beg)
            if (code != 1 or channels not in (1, 2) or not 8000 <= rate <= 192000
                    or bits not in (8, 16, 24, 32) or stride != channels * bits // 8 or bitrate != rate * stride):
                return False
            fmt = stride
        if key == b"data":
            if data is not None:
                return False
            data = size
    return False


def recognizable(raw, suffix):
    if suffix == ".wav":
        return pcm_wav(raw)
    if suffix == ".png":
        if len(raw) < 33 or raw[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
            return False
        width, height = struct.unpack_from(">II", raw, 16)
        return 1 <= width <= 4096 and 1 <= height <= 4096
    return len(raw) >= 12 and raw.startswith(b"\x1a\x45\xdf\xa3") and b"\x42\x82\x84webm" in raw[:256]


def collect(media_root, references):
    total = 0
    packaged = {}
    with project_root(media_root) as root:
        for path in references:
            parts = ref_path(path)
            kind = Path(parts[-1]).suffix.casefold()
            with descend(root, parts[:-1]) as folder:
                raw = base.bounded(folder, parts[-1], MAX_MEDIA - total)
            need(recognizable(raw, kind), "Localized media does not match its declared format.")
            total += len(raw)
            packaged[path] = {"mime": MIMES[kind], "data": base64.b64encode(raw).decode("ascii"),
                              "sha256": sha(raw)}
    return packaged, total


def package(base_dir, catalog_path, media_root, destination):
    encoded, wasm_sha, seed = base.verified_wasm(base_dir)
    source = Path(catalog_path)
    with project_root(source.parent) as fd:
        catalog_bytes = base.bounded(fd, source.name, MAX_CATALOG)
    doc = decode(catalog_bytes)
    media, total = collect(media_root, catalog(doc))
    scripts = [(HERE.parent / "game-systems-web-runtime.js").read_text(encoding="utf-8")]
    scripts.extend((HERE / name).read_text(encoding="utf-8") for name in MODULES)
    player = (HERE / "player.js").read_text(encoding="utf-8")
    need(all("</script" not in text.lower() for text in (*scripts, player)),
         "Unexpected closing script marker in installed source.")
    payload = json.dumps({"catalog": doc, "media": media}, ensure_ascii=True, sort_keys=True,
                         separators=(",", ":"))
    as_string = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    scripts.insert(1, "globalThis.MossrailLocalizationData = JSON.parse(" + as_string + ");")
    template = (HERE / "player.html").read_text(encoding="utf-8")
    marker = "<script>@OF_JS@</script>"
    need(template.count(marker) == 1, "Missing or ambiguous trusted player marker.")
    template = template.replace(marker, "@OF_EXTENSIONS@\n" + marker)
    values = {"TITLE": html.escape("Mossrail · localização"), "WASM": encoded, "JS": player,
              "SEED": "" if seed is None else str(seed),
              "EXTENSIONS": "\n".join("<script>" + text + "</script>" for text in scripts)}
    output = re.sub(r"@OF_(TITLE|WASM|JS|SEED|EXTENSIONS)@", lambda m: values[m[1]], template).encode("utf-8")
    destination = Path(destination)
    with project_root(destination.parent) as fd:
        write_new(fd, destination.name, output, mode=0o644)
    return {"ok": True, "index_sha256": sha(output), "wasm_sha256": wasm_sha,
            "catalog_sha256": sha(catalog_bytes), "media_bytes": total, "media_count": len(media),
            "media": {path: row["sha256"] for path, row in media.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("base_dir", type=Path)
    for name in ("catalog", "media-root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = package(args.base_dir, args.catalog, args.media_root, args.out)
    except (OSError, ValueError, InventoryError, Fault) as exc:
        print(f"package-localization: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
