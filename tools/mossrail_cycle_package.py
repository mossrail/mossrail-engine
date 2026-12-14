"""Build and verify one local deterministic Linux game-cycle archive."""
import gzip
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import tarfile

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_document import Fault, decode, fail, write_new

SCHEMA = "mossrail.cycle-package/v1"
MANIFEST = "manifest.json"
MAX_FILE = 32 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024
MAX_ARCHIVE = MAX_TOTAL + 2 * 1024 * 1024
MAX_MEMBERS = 256
FNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\Z")
BASIC = {"project.json", "input.json"}
ASSETS = {"music": {".mml", ".json"}, "sfx": {".json", ".mml"}, "sprites": {".json", ".png"}}
MODES = {"engine": 0o755, "play.sh": 0o755}


def require(ok, message):
    if not ok:
        fail("MR_CYCLE_PACKAGE", message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frames_ok(frames):
    return type(frames) is int and 1 <= frames <= 3000


def play(frames):
    return ("""#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    printf '%s\\n' 'Usage: ./play.sh OUTPUT_DIRECTORY' >&2
    exit 2
fi
case "$1" in
    /*) output=$1 ;;
    *) output=$PWD/$1 ;;
esac
if [ -e "$output" ] || [ -L "$output" ]; then
    printf '%s\\n' 'Choose a new output directory.' >&2
    exit 2
fi
base=$(CDPATH= cd -P -- "$(dirname -- "$0")" && pwd)
exec "$base/engine" --project "$base/project/project.json" --input "$base/project/input.json" \\
    --frames """ + str(frames) + """ --headless 1 --ecs 1 --out "$output"
""").encode("ascii")


def asset_name(directory, name):
    return FNAME.fullmatch(name) and Path(name).suffix.casefold() in ASSETS[directory]


def expected_name(name):
    if name in MODES or name == MANIFEST:
        return True
    parts = name.split("/")
    return parts[0] == "project" and (
        len(parts) == 2 and parts[1] in BASIC | {"map.txt"} or
        len(parts) == 3 and parts[1] in ASSETS and asset_name(parts[1], parts[2]))


def read_at(fd, name, cap=MAX_FILE):
    with file_fd(fd, name) as (source, info):
        require(0 < info.st_size <= cap, "Package input is empty or outside the byte budget.")
        with os.fdopen(os.dup(source), "rb") as stream:
            raw = stream.read(info.st_size + 1)
        require(len(raw) == info.st_size, "Package input changed during reading.")
        return raw


def allowed_elf(raw):
    return len(raw) >= 64 and raw[:4] == b"\x7fELF" and raw[4] in (1, 2) and raw[5] in (1, 2)


def project_inputs(path, add):
    with project_root(path) as root:
        for name in sorted(BASIC):
            add("project/" + name, read_at(root, name))
        try:
            add("project/map.txt", read_at(root, "map.txt"))
        except FileNotFoundError:
            pass
        for dirname in sorted(ASSETS):
            try:
                with descend(root, (dirname,)) as folder:
                    with os.scandir(folder) as entries:
                        names = []
                        for n, entry in enumerate(entries):
                            require(n < MAX_MEMBERS and asset_name(dirname, entry.name),
                                    "Unreviewed filename in a packaged project asset directory.")
                            names.append(entry.name)
                    for name in sorted(names):
                        add(f"project/{dirname}/{name}", read_at(folder, name))
            except FileNotFoundError:
                try:
                    os.stat(dirname, dir_fd=root, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise


def manifest(files, frames):
    return {"schema": SCHEMA, "entrypoint": "play.sh", "frames": frames,
            "files": [{"path": name, "sha256": digest(files[name]), "size": len(files[name])}
                      for name in sorted(files)]}


def serialized(document):
    return (json.dumps(document, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def tar_bytes(files):
    output = BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in sorted(files):
            data = files[name]
            entry = tarfile.TarInfo(name)
            entry.mode = MODES.get(name, 0o644)
            entry.size = len(data)
            archive.addfile(entry, BytesIO(data))
    return output.getvalue()


def summary(raw, count, frames, tar_size):
    return {"sha256": digest(raw), "bytes": len(raw), "file_count": count,
            "entrypoint": "play.sh", "frames": frames, "uncompressed_tar_bytes": tar_size}


def build(engine, project_dir, out_path, metadata):
    require(type(metadata) is dict, "Expected local package metadata.")
    frames = metadata.get("frames", 200)
    require(frames_ok(frames), "Package frame count must be 1 to 3000.")
    files = {}
    total = 0

    def add(name, raw):
        nonlocal total
        total += len(raw)
        require(total <= MAX_TOTAL and len(files) < MAX_MEMBERS - 1
                and name.casefold() not in {key.casefold() for key in files},
                "Package content exceeds limits or contains colliding paths.")
        files[name] = raw

    try:
        engine = Path(engine)
        with project_root(engine.parent) as fd:
            add("engine", read_at(fd, engine.name))
        require(allowed_elf(files["engine"]), "Expected a native ELF engine.")
        project_inputs(project_dir, add)
        add("play.sh", play(frames))
        files[MANIFEST] = serialized(manifest(files, frames))
        tar = tar_bytes(files)
        compressed = BytesIO()
        with gzip.GzipFile(filename="", fileobj=compressed, mode="wb", mtime=0) as stream:
            stream.write(tar)
        raw = compressed.getvalue()
        require(len(raw) <= MAX_ARCHIVE, "Package exceeds the archive byte budget.")
        output = Path(out_path)
        with project_root(output.parent) as folder:
            write_new(folder, output.name, raw, mode=0o644)
    except (OSError, InventoryError, TypeError, ValueError, tarfile.TarError) as exc:
        raise Fault("MR_CYCLE_PACKAGE", "Cannot safely build the local package.") from exc
    return summary(raw, len(files), frames, len(tar))


def verify(path):
    """Verify the strict archive layout from bounded bytes, without extraction."""
    try:
        item = Path(path)
        with project_root(item.parent) as fd:
            raw = read_at(fd, item.name, MAX_ARCHIVE)
        with gzip.GzipFile(fileobj=BytesIO(raw)) as stream:
            tar = stream.read(MAX_ARCHIVE + 1)
        require(len(tar) <= MAX_ARCHIVE, "Uncompressed package exceeds its budget.")
        files = {}
        folded = set()
        total = 0
        with tarfile.open(fileobj=BytesIO(tar), mode="r:") as archive:
            for member in archive:
                name = member.name
                require(member.type == tarfile.REGTYPE and expected_name(name) and name.casefold() not in folded
                        and len(files) < MAX_MEMBERS and 0 < member.size <= MAX_FILE
                        and member.mode == MODES.get(name, 0o644),
                        "Unexpected, unsafe or oversized package member.")
                total += member.size
                require(total <= MAX_TOTAL + 65_536, "Package members exceed the byte budget.")
                folded.add(name.casefold())
                file = archive.extractfile(member)
                require(file is not None, "Package member bytes are unavailable.")
                with file:
                    files[name] = file.read()
                require(len(files[name]) == member.size, "Package member is incomplete.")
        require(MANIFEST in files and MODES.keys() <= files.keys()
                and {"project/" + name for name in BASIC} <= files.keys(),
                "Package is missing its manifest, engine, launcher or project inputs.")
        require(len(files[MANIFEST]) <= 65_536, "Manifest exceeds the byte budget.")
        declared = decode(files[MANIFEST])
        require(type(declared) is dict and frames_ok(declared.get("frames")), "Invalid package manifest.")
        frames = declared["frames"]
        payload = {name: data for name, data in files.items() if name != MANIFEST}
        require(allowed_elf(files["engine"]) and files["play.sh"] == play(frames)
                and files[MANIFEST] == serialized(manifest(payload, frames)) and tar == tar_bytes(files),
                "Package digest, launcher, manifest or canonical archive mismatch.")
    except (OSError, EOFError, InventoryError, TypeError, ValueError, tarfile.TarError) as exc:
        raise Fault("MR_CYCLE_PACKAGE", "Cannot safely verify the local package.") from exc
    except Fault as exc:
        if exc.data["code"] == "MR_CYCLE_PACKAGE":
            raise
        raise Fault("MR_CYCLE_PACKAGE", "Invalid package manifest.") from exc
    return summary(raw, len(files), frames, len(tar))
