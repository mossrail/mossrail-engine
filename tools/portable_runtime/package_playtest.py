#!/usr/bin/env python3
"""Rebuild a pinned portable WASM game with the installed local playtest UI."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from package_accessibility import verified_wasm
from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, write_new

HERE = Path(__file__).resolve().parent
MODULES = ("playtest-session.js", "playtest-panel.js", "playtest-boot.js")
CSP = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
       "script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; "
       "img-src data: blob:; base-uri 'none'; form-action 'none'\">")


def package(base_dir, destination):
    """Rebuild from trusted scripts; never copy the input HTML wrapper."""
    encoded, wasm_sha, seed = verified_wasm(base_dir)
    scripts = [(HERE / name).read_text(encoding="utf-8") for name in MODULES]
    player = (HERE / "player.js").read_text(encoding="utf-8")
    if any("</script" in source.lower() for source in (*scripts, player)):
        raise ValueError("Unexpected closing script marker in installed source.")
    template = (HERE / "player.html").read_text(encoding="utf-8")
    marker = "<script>@OF_JS@</script>"
    if template.count(marker) != 1 or template.count("<head>") != 1:
        raise ValueError("Missing or ambiguous trusted player marker.")
    template = template.replace("<head>", "<head>\n" + CSP, 1)
    template = template.replace(marker, "@OF_EXTENSIONS@\n" + marker, 1)
    values = {"TITLE": "Mossrail · playtest local", "WASM": encoded, "JS": player,
              "SEED": "" if seed is None else str(seed),
              "EXTENSIONS": "\n".join("<script>" + js + "</script>" for js in scripts)}
    output = re.sub(r"@OF_(TITLE|WASM|JS|SEED|EXTENSIONS)@", lambda m: values[m[1]], template).encode("utf-8")
    destination = Path(destination)
    with project_root(destination.parent) as parent:
        write_new(parent, destination.name, output, mode=0o644)
    return {"ok": True, "index_sha256": hashlib.sha256(output).hexdigest(), "wasm_sha256": wasm_sha}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("base_dir", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        report = package(args.base_dir, args.out)
    except (OSError, ValueError, InventoryError, Fault) as exc:
        print(f"package-playtest: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
