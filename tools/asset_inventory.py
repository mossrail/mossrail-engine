#!/usr/bin/env python3
"""Versioned, offline, read-only Mossrail asset inventory and provenance verification."""
import argparse
from collections import defaultdict
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import PurePosixPath
import stat
import sys
import unicodedata

SCHEMA = "mossrail.asset-inventory/v1"
FORMATS = {
    "image": "png jpg jpeg webp bmp tga tiff tif svg",
    "texture": "dds ktx2 exr hdr",
    "model": "gltf glb obj fbx usd usda usdc usdz",
    "audio": "wav ogg flac mp3 opus",
    "font": "ttf otf woff2",
    "data": "json yaml yml toml csv txt",
    "map": "tmx ldtk",
    "animation": "bvh",
    "video": "mp4 webm",
}
CATEGORY = {ext: kind for kind, exts in FORMATS.items() for ext in exts.split()}
ORIGINS = {"authored", "generated", "licensed", "user-supplied", "derived"}
DIGITS = frozenset("0123456789abcdef")
CONTROL = frozenset(chr(i) for i in (*range(32), 127))
# These aren't art assets, even if a project accidentally places them inside assets/.
PRIVATE_SUFFIXES = {".key", ".pem", ".p12", ".jks", ".keystore", ".env"}
PRIVATE_NAMES = {"credentials.json", "secrets.json"}
MAX_MANIFEST = 2 * 1024 * 1024
MAX_ENTRIES = 16384
MAX_DEPTH = 32
READ_CHUNK = 256 * 1024


class InventoryError(Exception):
    def __init__(self, code, message, path=None):
        super().__init__(message)
        self.code, self.path = code, path


def fail(code, message, path=None):
    raise InventoryError(code, message, path)


def valid_component(name):
    return (
        name not in ("", ".", "..") and not name.startswith(".")
        and not any(c in CONTROL or c in "/\\:" or 0xd800 <= ord(c) <= 0xdfff for c in name)
        and unicodedata.normalize("NFC", name) == name
        and len(name.encode("utf-8")) <= 255
    )


def relparts(path):
    if not isinstance(path, str) or len(path) > 8192:
        fail("MR_ASSET_PATH", "Expected a nonempty project-relative NFC path.")
    pieces = path.split("/")
    if len(pieces) > MAX_DEPTH or not all(valid_component(p) for p in pieces):
        fail("MR_ASSET_PATH", "Expected a relative NFC path without hidden, dot, or parent components.")
    return pieces


def flags(name):
    if not hasattr(os, name):
        fail("MR_ASSET_PLATFORM", "Asset inventory requires POSIX descriptor-relative no-follow operations.")
    return getattr(os, name)


def inode(st):
    return st.st_dev, st.st_ino


def snapshot(st):
    return (*inode(st), st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_nlink)


@contextmanager
def project_root(path):
    fd = None
    try:
        # Do not dereference any component, including an intermediate symlink.
        absolute = os.path.abspath(os.fspath(path))
        fd = os.open("/", os.O_RDONLY | flags("O_DIRECTORY"))
        for piece in filter(None, absolute.split("/")):
            child = os.open(piece, os.O_RDONLY | flags("O_DIRECTORY") | flags("O_NOFOLLOW"), dir_fd=fd)
            os.close(fd)
            fd = child
    except (OSError, TypeError, ValueError) as exc:
        if fd is not None:
            os.close(fd)
        raise InventoryError("MR_ASSET_ROOT", "Cannot open a real project root without following links.") from exc
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def descend(base, parts):
    fd = os.dup(base)
    try:
        for piece in parts:
            child = os.open(piece, os.O_RDONLY | flags("O_DIRECTORY") | flags("O_NOFOLLOW"), dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def file_fd(directory, name, expected=None):
    if expected is None:
        expected = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(expected.st_mode) or expected.st_nlink != 1:
        fail("MR_ASSET_NOT_PLAIN_FILE", "Symbolic links, hard-linked files and special files are not read.")
    fd = os.open(name, os.O_RDONLY | flags("O_NOFOLLOW") | flags("O_NONBLOCK"), dir_fd=directory)
    try:
        got = os.fstat(fd)
        if not stat.S_ISREG(got.st_mode) or snapshot(expected) != snapshot(got):
            fail("MR_ASSET_CHANGED", "File changed while it was being scanned.")
        yield fd, got
        if (
            snapshot(os.fstat(fd)) != snapshot(got)
            or snapshot(os.stat(name, dir_fd=directory, follow_symlinks=False)) != snapshot(got)
        ):
            fail("MR_ASSET_CHANGED", "File changed while it was being scanned.")
    finally:
        os.close(fd)


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            fail("MR_ASSET_MANIFEST", "Duplicate key in provenance manifest.")
        out[key] = value
    return out


def plain_text(value, limit):
    return (
        isinstance(value, str) and 1 <= len(value) <= limit and bool(value.strip())
        and not any(c in CONTROL or 0xd800 <= ord(c) <= 0xdfff for c in value)
    )


def read_manifest(fd, manifest_path, scope):
    parts = relparts(manifest_path)
    try:
        with descend(fd, parts[:-1]) as parent:
            with file_fd(parent, parts[-1]) as (file, st):
                if st.st_size > MAX_MANIFEST:
                    fail("MR_ASSET_MANIFEST_LIMIT", "Provenance manifest exceeds 2 MiB.", manifest_path)
                raw = bytearray()
                while len(raw) <= MAX_MANIFEST:
                    part = os.read(file, min(MAX_MANIFEST + 1 - len(raw), READ_CHUNK))
                    if not part:
                        break
                    raw.extend(part)
                if len(raw) != st.st_size:
                    fail("MR_ASSET_CHANGED", "Provenance manifest changed during reading.", manifest_path)
                def unsupported(_):
                    fail("MR_ASSET_MANIFEST", "Non-standard JSON number in provenance manifest.")
                data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=unsupported)
    except InventoryError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise InventoryError("MR_ASSET_MANIFEST", "Cannot read a valid UTF-8 provenance manifest.", manifest_path) from exc
    if (
        not isinstance(data, dict) or data.keys() != {"version", "assets"}
        or type(data["version"]) is not int or data["version"] != 1
        or not isinstance(data["assets"], list) or len(data["assets"]) > MAX_ENTRIES
    ):
        fail("MR_ASSET_MANIFEST", "Expected version 1 and an assets list of at most 16384 entries.", manifest_path)
    entries = {}
    folded = set()
    required = {"path", "sha256", "license", "origin", "credit"}
    optional = {"source", "notes"}
    for entry in data["assets"]:
        if not isinstance(entry, dict) or not required <= entry.keys() or entry.keys() - required - optional:
            fail("MR_ASSET_MANIFEST", "Each record must provide path, sha256, license, origin and credit.", manifest_path)
        path = "/".join(relparts(entry["path"]))
        digest = entry["sha256"]
        if (
            not path.startswith(scope + "/") or path == manifest_path or path.casefold() in folded
            or not isinstance(digest, str) or len(digest) != 64 or any(c not in DIGITS for c in digest)
            or not isinstance(entry["origin"], str) or entry["origin"] not in ORIGINS
            or not plain_text(entry["license"], 120) or not plain_text(entry["credit"], 200)
            or any(k in entry and not plain_text(entry[k], 1024) for k in optional)
            or (entry["origin"] in {"generated", "licensed", "derived"} and "source" not in entry)
        ):
            fail("MR_ASSET_MANIFEST", "Invalid, out-of-scope, or colliding provenance record.", path)
        entries[path] = entry
        folded.add(path.casefold())
    return entries


def expected_signature(ext, header):
    # Container identifiers, not decoding / validation of all chunks.
    if ext == "wav":
        return len(header) >= 12 and header[:4] in {b"RIFF", b"RF64", b"BW64"} and header[8:12] == b"WAVE"
    if ext == "webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    if ext in {"ttf", "otf"}:
        return header.startswith((b"OTTO", b"\x00\x01\x00\x00", b"true", b"typ1"))
    if ext in {"tif", "tiff"}:
        return header.startswith((b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"))
    signatures = {
        "png": b"\x89PNG\r\n\x1a\n", "jpg": b"\xff\xd8\xff", "jpeg": b"\xff\xd8\xff",
        "bmp": b"BM", "webm": b"\x1a\x45\xdf\xa3", "exr": b"v/1\x01",
        "dds": b"DDS ", "ktx2": b"\xabKTX 20\xbb\r\n\x1a\n",
        "flac": b"fLaC", "ogg": b"OggS", "opus": b"OggS",
        "glb": b"glTF", "woff2": b"wOF2",
    }
    return ext not in signatures or header.startswith(signatures[ext])


def record(path, severity, code, message):
    return {"path": path, "severity": severity, "code": code, "message": message}


def inventory(root, scope="assets", manifest=None, *, require_provenance=False,
              entry_limit=MAX_ENTRIES, max_file_bytes=256 * 1024**2, max_total_bytes=2 * 1024**3):
    parts = relparts(scope)
    if (
        type(entry_limit) is not int or not 1 <= entry_limit <= MAX_ENTRIES
        or type(max_file_bytes) is not int or not 1 <= max_file_bytes <= 1024**3
        or type(max_total_bytes) is not int or not 1 <= max_total_bytes <= 8 * 1024**3
    ):
        fail("MR_ASSET_LIMIT", "Invalid scan limits.")
    rows, diagnostics = {}, []
    checked_bytes = visited = 0
    incomplete = False

    def add(path, severity, code, message):
        diagnostics.append(record(path, severity, code, message))

    def walk(fd, prefix, depth, root_dev):
        nonlocal checked_bytes, visited, incomplete
        if depth > MAX_DEPTH:
            add(prefix, "error", "MR_ASSET_LIMIT", "Directory nesting limit exceeded.")
            incomplete = True
            return
        names = []
        with os.scandir(fd) as scan:
            for entry in scan:
                visited += 1
                if visited > entry_limit:
                    fail("MR_ASSET_LIMIT", "Entry limit exhausted; no partial inventory is returned.")
                names.append(entry.name)
        folded = defaultdict(list)
        for name in names:
            if valid_component(name):
                folded[name.casefold()].append(name)
        collisions = {n for vals in folded.values() if len(vals) > 1 for n in vals}
        for name in sorted(names):
            if name.startswith("."):
                continue
            path = prefix + "/" + name
            if not valid_component(name):
                add(prefix, "error", "MR_ASSET_PATH", "Skipped an invalid or nonportable path component.")
                incomplete = True
                continue
            if name in collisions:
                add(path, "error", "MR_ASSET_COLLISION", "Case-folded path collision; file or subtree was not read.")
                incomplete = True
                continue
            if path == manifest or PurePosixPath(name).suffix.lower() in PRIVATE_SUFFIXES or name.casefold() in PRIVATE_NAMES:
                continue
            try:
                st = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if st.st_dev != root_dev:
                    fail("MR_ASSET_MOUNT", "Cross-device mount points are not scanned.")
                if stat.S_ISDIR(st.st_mode):
                    with descend(fd, [name]) as child:
                        if inode(os.fstat(child)) != inode(st):
                            fail("MR_ASSET_CHANGED", "Directory changed while it was being scanned.")
                        walk(child, path, depth + 1, root_dev)
                        if inode(os.stat(name, dir_fd=fd, follow_symlinks=False)) != inode(st):
                            fail("MR_ASSET_CHANGED", "Directory changed while it was being scanned.")
                    continue
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                    fail("MR_ASSET_NOT_PLAIN_FILE", "Symbolic links, hard-linked files and special files are not read.")
                if st.st_size > max_file_bytes:
                    fail("MR_ASSET_FILE_LIMIT", "File exceeds the byte limit.")
                if checked_bytes + st.st_size > max_total_bytes:
                    fail("MR_ASSET_LIMIT", "Total byte limit exhausted; no partial inventory is returned.")
                with file_fd(fd, name, st) as (file, _):
                    digest = hashlib.sha256()
                    left = st.st_size
                    header = b""
                    while left:
                        block = os.read(file, min(left, READ_CHUNK))
                        if not block:
                            fail("MR_ASSET_CHANGED", "File changed while it was being scanned.")
                        if not header:
                            header = block[:32]
                        left -= len(block)
                        checked_bytes += len(block)
                        digest.update(block)
                ext = PurePosixPath(name).suffix.lower().lstrip(".")
                if not expected_signature(ext, header):
                    add(path, "error", "MR_ASSET_SIGNATURE", "File header does not match its declared extension.")
                rows[path] = {
                    "path": path, "kind": CATEGORY.get(ext, "other"), "format": ext or None,
                    "bytes": st.st_size, "sha256": digest.hexdigest(),
                }
            except InventoryError as exc:
                if exc.code == "MR_ASSET_LIMIT":
                    raise
                incomplete = True
                add(path, "error", exc.code, str(exc))
            except OSError:
                incomplete = True
                add(path, "error", "MR_ASSET_IO", "Asset unavailable or changed during the scan.")

    with project_root(root) as fd:
        declared = read_manifest(fd, manifest, scope) if manifest is not None else {}
        try:
            with descend(fd, parts) as assets:
                if os.fstat(assets).st_dev != os.fstat(fd).st_dev:
                    fail("MR_ASSET_MOUNT", "Cross-device asset scope is not scanned.", scope)
                walk(assets, scope, len(parts), os.fstat(assets).st_dev)
        except OSError as exc:
            raise InventoryError("MR_ASSET_SCOPE", "Cannot open a real project-relative asset directory.", scope) from exc

    content = defaultdict(list)
    for path, row in rows.items():
        info = declared.get(path)
        row["provenance"] = {k: v for k, v in info.items() if k not in {"path", "sha256"}} if info else None
        content[row["sha256"]].append(path)
        if info and info["sha256"] != row["sha256"]:
            add(path, "error", "MR_ASSET_HASH", "Asset differs from its provenance manifest SHA-256.")
        if not info and require_provenance:
            add(path, "error", "MR_ASSET_UNDECLARED", "Asset has no declared provenance.")
    for missing in declared.keys() - rows.keys():
        add(missing, "error", "MR_ASSET_MISSING", "Declared asset was not scanned or does not exist.")
    groups = []
    for digest, paths in sorted(content.items()):
        if len(paths) > 1:
            groups.append({"sha256": digest, "paths": sorted(paths)})
    diagnostics.sort(key=lambda d: (d["path"], d["severity"], d["code"], d["message"]))
    return {
        "schema": SCHEMA, "ok": not any(d["severity"] == "error" for d in diagnostics),
        "scope": scope, "complete": not incomplete,
        "counts": {"assets": len(rows), "bytes_read": checked_bytes, "entries_seen": visited, "duplicate_groups": len(groups)},
        "assets": [rows[k] for k in sorted(rows)], "duplicates": groups, "diagnostics": diagnostics,
    }


class Parser(argparse.ArgumentParser):
    def error(self, message):
        fail("MR_ASSET_USAGE", message)


def main(argv=None):
    try:
        cli = Parser(description=__doc__)
        cli.add_argument("verb", choices=["scan", "verify"])
        cli.add_argument("--root", required=True)
        cli.add_argument("--scope", default="assets")
        cli.add_argument("--manifest")
        cli.add_argument("--limit", type=int, default=128, help="Maximum rows per list. Use 0 to return counts only.")
        cli.add_argument("--offset", type=int, default=0)
        cli.add_argument("--kind", choices=[*FORMATS, "other"], help="Filter returned asset rows, not verification.")
        cli.add_argument("--prefix", help="Filter returned asset rows by a project-relative path prefix.")
        cli.add_argument("--sha256", help="Filter returned asset rows by an exact SHA-256.")
        cli.add_argument("--max-entries", type=int, default=MAX_ENTRIES)
        cli.add_argument("--max-file-bytes", type=int, default=256*1024**2)
        cli.add_argument("--max-total-bytes", type=int, default=2*1024**3)
        args = cli.parse_args(argv)
        if not 0 <= args.limit <= 1024 or not 0 <= args.offset <= 2 * MAX_ENTRIES:
            fail("MR_ASSET_LIMIT", "Expected limit 0..1024 and offset 0..32768.")
        if args.prefix is not None:
            relparts(args.prefix)
        if args.sha256 is not None and (len(args.sha256) != 64 or any(c not in DIGITS for c in args.sha256)):
            fail("MR_ASSET_USAGE", "Expected a lowercase SHA-256.")
        result = inventory(
            args.root, args.scope, args.manifest or ("mossrail.assets.json" if args.verb == "verify" else None),
            require_provenance=args.verb == "verify", entry_limit=args.max_entries,
            max_file_bytes=args.max_file_bytes, max_total_bytes=args.max_total_bytes,
        )
        result["assets"] = [
            row for row in result["assets"]
            if (args.kind is None or row["kind"] == args.kind)
            and (args.prefix is None or row["path"] == args.prefix or row["path"].startswith(args.prefix + "/"))
            and (args.sha256 is None or row["sha256"] == args.sha256)
        ]
        if args.sha256 is not None:
            result["duplicates"] = [x for x in result["duplicates"] if x["sha256"] == args.sha256]
        result["pagination"] = {
            "offset": args.offset, "limit": args.limit,
            "totals": {key: len(result[key]) for key in ("assets", "duplicates", "diagnostics")},
        }
        for key in ("assets", "diagnostics"):
            result[key] = result[key][args.offset:args.offset+args.limit]
        # A single duplicate group can include many paths; CLI outputs group summaries
        # with individually paged membership to avoid returning an unbounded group.
        result["duplicates"] = [
            {"sha256": x["sha256"], "count": len(x["paths"])}
            for x in result["duplicates"][args.offset:args.offset+args.limit]
        ]
        print(json.dumps(result, ensure_ascii=True, separators=(",", ":"), sort_keys=True))
        return 0 if result["ok"] else 1
    except InventoryError as exc:
        print(json.dumps({
            "schema": SCHEMA, "ok": False, "complete": False,
            "error": record(exc.path, "error", exc.code, str(exc))
        }, separators=(",", ":"), sort_keys=True))
        return 2


if __name__ == "__main__":
    sys.exit(main())
