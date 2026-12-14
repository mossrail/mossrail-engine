#!/usr/bin/env python3
"""Package the audited static dependencies of a Mossrail scene as a reproducible ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import sys
import zipfile

sys.dont_write_bytecode = True
from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import Audit, MAX_INPUT, MAX_EDGES, MAX_NODES, ref_path

VERSION = "mossrail.scene-bundle/v1"
MANIFEST = ".mossrail-bundle.json"
CHUNK = 256 * 1024


def encode(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def entry(path):
    info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    info.compress_type = zipfile.ZIP_STORED
    return info


def manifest(root, scene, kind):
    audit = Audit(root, MAX_NODES, MAX_EDGES, MAX_INPUT)
    audit.visit(scene, kind, scene, ())
    if audit.errors or audit.limit_hit:
        exc = InventoryError("MR_BUNDLE_AUDIT", "Cannot package an incomplete scene graph.")
        exc.findings = audit.errors
        raise exc
    if any(edge["kind"] == "gameplay-project" for edge in audit.edges):
        raise InventoryError("MR_BUNDLE_UNSUPPORTED",
            "Stage replay projects use an unaudited internal graph; packaging is not supported.")
    return {"schema": VERSION, "scene": scene, "kind": kind,
            "files": [audit.nodes[path][0] for path in sorted(audit.nodes)]}


def copy_checked(root, row, archive):
    parts = ref_path(row["path"])
    digest = hashlib.sha256()
    info = entry(row["path"])
    info.file_size = row["bytes"]
    with descend(root, parts[:-1]) as directory:
        with file_fd(directory, parts[-1]) as (fd, file_stat):
            if file_stat.st_size != row["bytes"]:
                raise InventoryError("MR_BUNDLE_CHANGED", "Asset size changed after audit.", row["path"])
            remaining = row["bytes"]
            with archive.open(info, "w") as target:
                while remaining:
                    piece = os.read(fd, min(remaining, CHUNK))
                    if not piece:
                        raise InventoryError("MR_BUNDLE_CHANGED", "Asset was truncated after audit.", row["path"])
                    remaining -= len(piece)
                    digest.update(piece)
                    target.write(piece)
            if digest.hexdigest() != row["sha256"]:
                raise InventoryError("MR_BUNDLE_CHANGED", "Asset content changed after audit.", row["path"])


def archive_to(root, directory, name, description):
    temp = ".mossrail-bundle-" + secrets.token_hex(16)
    # The destination is absent until after all entries have passed re-verification.
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "w+b") as handle:
            with zipfile.ZipFile(handle, "w", allowZip64=False) as archive:
                archive.writestr(entry(MANIFEST), encode(description))
                for file in description["files"]:
                    copy_checked(root, file, archive)
            handle.flush()
            size = handle.tell()
            handle.seek(0)
            digest = hashlib.sha256()
            for block in iter(lambda: handle.read(CHUNK), b""):
                digest.update(block)
            os.fsync(handle.fileno())
            os.link(temp, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        return {"bytes": size, "sha256": digest.hexdigest()}
    finally:
        os.unlink(temp, dir_fd=directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--scene", required=True, help="Path relative to --root.")
    parser.add_argument("--kind", choices=("scene", "studio"), default="scene")
    parser.add_argument("--out", required=True, type=Path, help="New .zip file; will never overwrite.")
    args = parser.parse_args()
    result = {"schema": VERSION, "ok": False}
    try:
        ref_path(args.scene)
        if args.out.suffix != ".zip":
            raise InventoryError("MR_BUNDLE_OUTPUT", "Output must end in .zip.")
        ref_path(args.out.name)
        with project_root(args.root) as root, project_root(args.out.parent) as destination:
            description = manifest(root, args.scene, args.kind)
            receipt = archive_to(root, destination, args.out.name, description)
        result.update(receipt, ok=True, scene=args.scene, files=len(description["files"]))
    except FileExistsError:
        result["error"] = {"code": "MR_BUNDLE_EXISTS", "message": "Output already exists; no file was overwritten."}
    except InventoryError as exc:
        result["error"] = {"code": exc.code, "message": str(exc)}
        if exc.path is not None:
            result["error"]["path"] = exc.path
        if hasattr(exc, "findings"):
            result["error"]["findings"] = exc.findings
    except (OSError, zipfile.LargeZipFile):
        result["error"] = {"code": "MR_BUNDLE_IO", "message": "Archive creation failed while reading or writing files."}
    print(encode(result).decode("ascii"), end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
