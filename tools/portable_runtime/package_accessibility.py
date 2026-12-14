#!/usr/bin/env python3
"""Rebuild a pinned portable game with the installed accessibility player."""
import argparse
import base64
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from asset_inventory import InventoryError, file_fd, project_root  # noqa: E402
from mossrail_document import Fault, decode, write_new  # noqa: E402

WASM = re.compile(rb'<script id="oficina-wasm" type="application/octet-stream">([a-zA-Z0-9+/=]+)</script>')
PIN = re.compile(r"[0-9a-f]{64}\Z")
MODULES = ("accessibility-prefs.js", "accessibility-panel.js", "accessibility-captions.js",
           "accessibility-boot.js")
ACTOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MAX_INDEX = 12 * 1024 * 1024


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def bounded(fd, name, limit):
    with file_fd(fd, name) as (source, info):
        if not 0 < info.st_size <= limit:
            raise ValueError("Portable input exceeds its byte budget or is empty.")
        with os.fdopen(os.dup(source), "rb") as stream:
            raw = stream.read(info.st_size + 1)
        if len(raw) != info.st_size:
            raise ValueError("Portable input changed during reading.")
    return raw


def verified_wasm(base_dir):
    """Return only the exact embedded module and metadata, never base markup."""
    with project_root(base_dir) as fd:
        identity = decode(bounded(fd, "IDENTIDADE.json", 16 * 1024))
        content = bounded(fd, "index.html", MAX_INDEX)
    if (type(identity) is not dict or any(type(identity.get(key)) is not str or not PIN.fullmatch(identity[key])
                                          for key in ("index_sha256", "wasm_sha256"))):
        raise ValueError("Portable identity must contain exact wrapper and WASM SHA-256 pins.")
    if sha(content) != identity["index_sha256"]:
        raise ValueError("Base index.html hash does not match IDENTIDADE.json.")
    payloads = WASM.findall(content)
    if len(payloads) != 1:
        raise ValueError("Missing or ambiguous portable WASM marker.")
    payload = base64.b64decode(payloads[0], validate=True)
    if not payload.startswith(b"\x00asm\x01\x00\x00\x00") or sha(payload) != identity["wasm_sha256"]:
        raise ValueError("WASM does not match the portable identity.")
    seed = identity.get("seed")
    if seed is not None and (type(seed) is not int or not 0 <= seed <= 0xffffffff):
        raise ValueError("Portable seed must be an unsigned 32-bit integer.")
    return payloads[0].decode("ascii"), identity["wasm_sha256"], seed


def transcript_data(path):
    if path is None:
        return {}, None
    source = Path(path)
    with project_root(source.parent) as fd:
        raw = bounded(fd, source.name, 64 * 1024)
    value = decode(raw)
    if (type(value) is not dict or len(value) > 32 or any(
        not ACTOR.fullmatch(actor) or type(text) is not str or not text.strip() or len(text) > 240
        or any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in text)
        for actor, text in value.items()
    )):
        raise ValueError("Invalid reviewed actor transcript map.")
    return value, sha(raw)


def package(base_dir, destination, title="Mossrail · acessibilidade", *, transcripts=None):
    if (type(title) is not str or not title.strip() or len(title) > 80 or
            any(ord(c) < 32 or ord(c) == 127 or 0xd800 <= ord(c) <= 0xdfff for c in title)):
        raise ValueError("Invalid portable title.")
    encoded, wasm_sha, seed = verified_wasm(base_dir)
    phrases, transcript_sha = transcript_data(transcripts)
    scripts = [(HERE / name).read_text(encoding="utf-8") for name in MODULES]
    safe_json = json.dumps(phrases, ensure_ascii=True, sort_keys=True).replace("<", "\\u003c")
    scripts.insert(-1, "globalThis.MossrailA11yTranscripts = " + safe_json + ";")
    player = (HERE / "player.js").read_text(encoding="utf-8")
    if any("</script" in js.lower() for js in (*scripts, player)):
        raise ValueError("Unexpected closing script marker in installed source.")
    template = (HERE / "player.html").read_text(encoding="utf-8")
    marker = "<script>@OF_JS@</script>"
    if template.count(marker) != 1:
        raise ValueError("Missing or ambiguous trusted player marker.")
    template = template.replace(marker, "@OF_EXTENSIONS@\n" + marker)
    values = {
        "TITLE": html.escape(title),
        "WASM": encoded,
        "JS": player,
        "SEED": "" if seed is None else str(seed),
        "EXTENSIONS": "\n".join("<script>" + js + "</script>" for js in scripts),
    }
    markup = re.sub(r"@OF_(TITLE|WASM|JS|SEED|EXTENSIONS)@", lambda m: values[m[1]], template)
    output = markup.encode("utf-8")
    destination = Path(destination)
    with project_root(destination.parent) as parent:
        write_new(parent, destination.name, output, mode=0o644)
    report = {"ok": True, "index_sha256": sha(output), "wasm_sha256": wasm_sha}
    if transcript_sha is not None:
        report["transcripts_sha256"] = transcript_sha
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("base_dir", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--transcripts", type=Path)
    parser.add_argument("--title", default="Mossrail · acessibilidade")
    args = parser.parse_args()
    try:
        report = package(args.base_dir, args.out, args.title, transcripts=args.transcripts)
    except (OSError, ValueError, InventoryError, Fault) as exc:
        print(f"package-accessibility: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
