#!/usr/bin/env python3
"""Rebuild a pinned portable game with reviewed localized narrative and voice."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from package_accessibility import bounded, verified_wasm
from package_localization import catalog, collect
from package_playtest import CSP as PLAYER_CSP
from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, write_new

HERE = Path(__file__).resolve().parent
LIMIT = 512 * 1024
PROFILE = {"version", "quest", "starts", "hooks", "catalog", "initial_locale"}
CSP = PLAYER_CSP.replace("img-src data: blob:;", "img-src data: blob:; media-src data: blob:;")
MODULES = ("localization-media.js", "narrative-session.js", "narrative-view.js", "narrative-boot.js")


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def objects(parent, key, maximum=128, *, optional=False):
    rows = parent.get(key, [] if optional else None)
    need(type(rows) is list and len(rows) <= maximum and all(type(row) is dict for row in rows),
         "Expected a bounded narrative table.")
    return rows


def validate(profile):
    need(type(profile) is dict and profile.keys() == PROFILE
         and type(profile["version"]) is int and profile["version"] == 1
         and type(profile["quest"]) is dict and type(profile["starts"]) is list
         and len(profile["starts"]) <= 128 and all(type(item) is str for item in profile["starts"])
         and type(profile["initial_locale"]) is str,
         "Expected the exact narrative profile v1 shape.")
    objects(profile, "hooks")
    localized = profile["catalog"]
    references = catalog(localized)
    need(all(Path(name).suffix.casefold() == ".wav" for name in references),
         "Narrative voice media must use reviewed local PCM WAV files.")
    locale_tables = {tag.casefold(): table for tag, table in localized["locales"].items()}
    need(profile["initial_locale"].casefold() in locale_tables, "Unknown initial narrative locale.")
    fallback = locale_tables[localized["fallback"].casefold()]
    quest = profile["quest"]

    def text(obj, key, optional=False):
        if optional and key not in obj:
            return
        value = obj.get(key)
        need(type(value) is str and value in fallback,
             "An authored narrative text key is not covered by the fallback locale.")

    for entry in objects(quest, "quests"):
        text(entry, "title")
        text(entry, "codex", optional=True)
        for stage in objects(entry, "stages", 64):
            text(stage, "title")
            for objective in objects(stage, "objectives", 32):
                text(objective, "text")
    for dialogue in objects(quest, "dialogues", optional=True):
        for node in objects(dialogue, "nodes", 64):
            text(node, "text")
            text(node, "speaker", optional=True)
            text(node, "subtitle", optional=True)
            for choice in objects(node, "choices", 32):
                text(choice, "text")
    return references


def validate_runtime(raw):
    """Validate the already-read profile through the installed gameplay reducer."""
    node = shutil.which("node")
    need(node is not None, "A local Node.js runtime is required for narrative validation.")
    script = ("const fs = require('node:fs');"
              "require(process.argv[1]).create(JSON.parse(fs.readFileSync(0,'utf8')));")
    try:
        checked = subprocess.run(
            [str(Path(node).resolve()), "-e", script, str((HERE / "narrative-session.js").resolve())], input=raw,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=12,
            cwd=HERE, env={"PATH": os.defpath, "LANG": "C"},
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError("Installed narrative validation did not complete.") from exc
    need(checked.returncode == 0, "The installed narrative runtime rejected this profile.")


def package(base_dir, profile_path, media_root, destination):
    encoded, wasm_sha, seed = verified_wasm(base_dir)
    source = Path(profile_path)
    with project_root(source.parent) as fd:
        raw_profile = bounded(fd, source.name, LIMIT)
    profile = decode(raw_profile)
    references = validate(profile)
    validate_runtime(raw_profile)
    media, _ = collect(media_root, references)
    scripts = [(HERE.parent / name).read_text(encoding="utf-8") for name in
               ("quest-web-runtime.js", "game-systems-web-runtime.js")]
    scripts.extend((HERE / name).read_text(encoding="utf-8") for name in MODULES)
    player = (HERE / "player.js").read_text(encoding="utf-8")
    need(all("</script" not in script.lower() for script in (*scripts, player)),
         "Unexpected closing script marker in installed source.")
    payload = json.dumps({"profile": profile, "media": media}, ensure_ascii=True,
                         sort_keys=True, separators=(",", ":"))
    safe = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    scripts.insert(2, "globalThis.MossrailNarrativeData = JSON.parse(" + safe + ");")
    template = (HERE / "player.html").read_text(encoding="utf-8")
    marker = "<script>@OF_JS@</script>"
    need(template.count(marker) == 1 and template.count("<head>") == 1,
         "Missing or ambiguous trusted player marker.")
    template = template.replace("<head>", "<head>\n" + CSP, 1)
    template = template.replace(marker, "@OF_EXTENSIONS@\n" + marker, 1)
    values = {"TITLE": "Mossrail · narrativa", "WASM": encoded, "JS": player,
              "SEED": "" if seed is None else str(seed),
              "EXTENSIONS": "\n".join("<script>" + script + "</script>" for script in scripts)}
    output = re.sub(r"@OF_(TITLE|WASM|JS|SEED|EXTENSIONS)@", lambda m: values[m[1]], template).encode("utf-8")
    destination = Path(destination)
    with project_root(destination.parent) as fd:
        write_new(fd, destination.name, output, mode=0o644)
    return {"ok": True, "index_sha256": sha(output), "wasm_sha256": wasm_sha,
            "profile_sha256": sha(raw_profile), "media_count": len(media),
            "media": {path: row["sha256"] for path, row in media.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("base_dir", type=Path)
    for name in ("profile", "media-root", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = package(args.base_dir, args.profile, args.media_root, args.out)
    except (OSError, ValueError, InventoryError, Fault) as exc:
        print(f"package-narrative: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
