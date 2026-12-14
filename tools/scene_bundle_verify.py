#!/usr/bin/env python3
"""Verify a Mossrail scene bundle or safely extract it into a new directory."""
import argparse
from contextlib import ExitStack
import ctypes
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import struct
import sys
import zipfile

sys.dont_write_bytecode = True
from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import MAX_INPUT, MAX_NODES, MAX_TARGET, ref_path, strict_json
from scene_bundle import CHUNK, MANIFEST, VERSION, encode

RECEIPT = "mossrail.scene-bundle-verification/v1"
MAX_MANIFEST = 2 * 1024 * 1024
MAX_CENTRAL = 5 * 1024 * 1024
MAX_ARCHIVE = MAX_INPUT + MAX_MANIFEST + 2 * MAX_CENTRAL
EOCD = struct.Struct("<4s4H2IH")
CENTRAL_HEADER = struct.Struct("<4s6H3I5H2I")
LOCAL_HEADER = struct.Struct("<4s5H3I2H")
HEX = frozenset("0123456789abcdef")


def fail(code, message, path=None):
    raise InventoryError(code, message, path)


def central_layout(handle, size):
    if not EOCD.size <= size <= MAX_ARCHIVE:
        fail("MR_BUNDLE_LIMIT", "Archive size is outside the allowed range.")
    handle.seek(size - EOCD.size)
    sig, disk, central_disk, disk_count, count, central_bytes, offset, comment = EOCD.unpack(handle.read(EOCD.size))
    if sig != b"PK\x05\x06" or disk or central_disk or disk_count != count or comment:
        fail("MR_BUNDLE_FORMAT", "Expected a single-disk, comment-free classic ZIP.")
    if not 2 <= count <= MAX_NODES + 1 or not 1 <= central_bytes <= MAX_CENTRAL:
        fail("MR_BUNDLE_LIMIT", "Central directory exceeds archive limits.")
    if offset + central_bytes != size - EOCD.size:
        fail("MR_BUNDLE_FORMAT", "ZIP directory positions are inconsistent.")
    # Bound actual header work, rather than trusting the EOCD count.
    handle.seek(offset)
    boundary = offset + central_bytes
    for _ in range(count):
        header = handle.read(CENTRAL_HEADER.size)
        if len(header) != CENTRAL_HEADER.size:
            fail("MR_BUNDLE_FORMAT", "Incomplete central ZIP record.")
        values = CENTRAL_HEADER.unpack(header)
        namesize, extra, remark = values[10:13]
        if (values[0] != b"PK\x01\x02" or not 1 <= namesize <= 4096 or extra or remark
                or handle.tell() + namesize > boundary):
            fail("MR_BUNDLE_FORMAT", "Invalid central ZIP record.")
        handle.seek(namesize, os.SEEK_CUR)
    if handle.tell() != boundary:
        fail("MR_BUNDLE_FORMAT", "ZIP central directory count is inconsistent.")
    handle.seek(0)
    return count, offset


def layout(handle, members, count, offset):
    if len(members) != count or members[0].filename != MANIFEST:
        fail("MR_BUNDLE_FORMAT", "Wrong number of members or missing first manifest.")
    paths = {}
    components = {}
    position = 0
    for index, item in enumerate(members):
        name = item.filename
        limit = MAX_MANIFEST if index == 0 else MAX_TARGET
        if item.file_size > limit:
            fail("MR_BUNDLE_LIMIT", "Member exceeds its size limit.", name[:1024])
        if name != item.orig_filename or item.is_dir() or item.flag_bits & ~0x800 or (
            item.compress_type != zipfile.ZIP_STORED or item.compress_size != item.file_size
            or item.extra or item.comment or item.volume or item.create_system != 3
            or (item.external_attr >> 16) != (stat.S_IFREG | 0o644)
        ):
            fail("MR_BUNDLE_FORMAT", "Only regular, uncompressed members in Mossrail format are accepted.")
        if index:
            parts = ref_path(name)
            for depth in range(1, len(parts) + 1):
                value = "/".join(parts[:depth])
                key = value.casefold()
                mode = depth == len(parts)
                old = components.setdefault(key, (value, mode))
                if old != (value, mode) or (mode and key in paths):
                    fail("MR_BUNDLE_CONFLICT", "Duplicate, case-colliding or file/directory-conflicting member.", name)
            paths[name.casefold()] = item
        if item.header_offset != position:
            fail("MR_BUNDLE_FORMAT", "Member offsets do not form one contiguous ZIP.")
        handle.seek(position)
        header = handle.read(LOCAL_HEADER.size)
        if len(header) != LOCAL_HEADER.size:
            fail("MR_BUNDLE_FORMAT", "Incomplete local ZIP record.")
        sig, _, flags, method, _, _, crc, compressed, uncompressed, namesize, extra = LOCAL_HEADER.unpack(header)
        encoded = name.encode("utf-8" if flags & 0x800 else "ascii")
        if (sig != b"PK\x03\x04" or flags != item.flag_bits or method != item.compress_type or extra
                or (crc, compressed, uncompressed) != (item.CRC, item.compress_size, item.file_size)
                or namesize != len(encoded) or handle.read(namesize) != encoded):
            fail("MR_BUNDLE_FORMAT", "Local and central ZIP records disagree.")
        position = handle.tell() + item.file_size
        if position > offset:
            fail("MR_BUNDLE_FORMAT", "A member overlaps the central directory.")
    if position != offset:
        fail("MR_BUNDLE_FORMAT", "ZIP contains undeclared bytes before the central directory.")


def manifest_check(archive, members):
    try:
        content = archive.read(members[0])
        spec = strict_json(content)
    except (ValueError, UnicodeError, RecursionError):
        fail("MR_BUNDLE_MANIFEST", "Cannot read a strict UTF-8 bundle manifest.")
    if (not isinstance(spec, dict) or set(spec) != {"schema", "scene", "kind", "files"}
            or spec["schema"] != VERSION or spec["kind"] not in ("scene", "studio")
            or not isinstance(spec["files"], list) or len(spec["files"]) + 1 != len(members)):
        fail("MR_BUNDLE_MANIFEST", "Incorrect manifest version, kind, or member count.")
    if content != encode(spec):
        fail("MR_BUNDLE_MANIFEST", "Manifest bytes are not the canonical Mossrail representation.")
    ref_path(spec["scene"])
    total = 0
    previous = None
    found = False
    for item, row in zip(members[1:], spec["files"]):
        if (not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}
                or row["path"] != item.filename or type(row["bytes"]) is not int
                or row["bytes"] != item.file_size or not isinstance(row["sha256"], str)
                or len(row["sha256"]) != 64 or not set(row["sha256"]) <= HEX
                or (previous is not None and previous >= item.filename)):
            fail("MR_BUNDLE_MANIFEST", "Manifest and ZIP members disagree or are not canonical.")
        previous = item.filename
        total += item.file_size
        found = found or item.filename == spec["scene"]
    if not found:
        fail("MR_BUNDLE_MANIFEST", "Entry scene is not in the archive.")
    if total > MAX_INPUT:
        fail("MR_BUNDLE_LIMIT", "Total asset bytes are over budget.")
    return spec, total


def target_directory(base, parts, stack):
    parent = base
    for part in parts:
        try:
            os.mkdir(part, 0o700, dir_fd=parent)
        except FileExistsError:
            pass
        parent = stack.enter_context(descend(parent, [part]))
    return parent


def verify_files(archive, members, spec, staging):
    for item, row in zip(members[1:], spec["files"]):
        digest = hashlib.sha256()
        read = 0
        with ExitStack() as stack:
            source = stack.enter_context(archive.open(item))
            target = None
            if staging is not None:
                parts = ref_path(item.filename)
                directory = target_directory(staging, parts[:-1], stack)
                out = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                              0o600, dir_fd=directory)
                target = stack.enter_context(os.fdopen(out, "wb"))
            while data := source.read(CHUNK):
                read += len(data)
                if read > row["bytes"]:
                    fail("MR_BUNDLE_LIMIT", "Member exceeded its declared length.", item.filename)
                digest.update(data)
                if target is not None:
                    target.write(data)
            if read != row["bytes"] or digest.hexdigest() != row["sha256"]:
                fail("MR_BUNDLE_DIGEST", "Member does not match the manifest SHA-256 and size.", item.filename)
    if staging is not None:
        out = os.open(MANIFEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=staging)
        with os.fdopen(out, "wb") as manifest:
            manifest.write(encode(spec))


def promote(parent, staging, output):
    # POSIX rename may silently replace an existing empty directory. Require Linux no-replace.
    if sys.platform != "linux":
        fail("MR_BUNDLE_PLATFORM", "Atomic extraction requires Linux renameat2 support.")
    try:
        renameat2 = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError:
        fail("MR_BUNDLE_PLATFORM", "Atomic extraction requires libc renameat2 support.")
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    renameat2.restype = ctypes.c_int
    if renameat2(parent, os.fsencode(staging), parent, os.fsencode(output), 1):
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno), output)


def process(path, output=None):
    with ExitStack() as stack:
        folder = stack.enter_context(project_root(path.parent))
        fd, info = stack.enter_context(file_fd(folder, path.name))
        handle = stack.enter_context(os.fdopen(os.dup(fd), "rb"))
        count, offset = central_layout(handle, info.st_size)
        archive = stack.enter_context(zipfile.ZipFile(handle, "r", allowZip64=False))
        members = archive.infolist()
        layout(handle, members, count, offset)
        spec, total = manifest_check(archive, members)
        if output is None:
            verify_files(archive, members, spec, None)
    if output is not None:
        # The source must still match archive metadata on exit, before promotion. This
        # second pass permits verification without retaining any archive payload in memory.
        with project_root(output.parent) as parent:
            name = output.name
            try:
                os.stat(name, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError(name)
            staging = ".mossrail-unpack-" + secrets.token_hex(16)
            os.mkdir(staging, 0o700, dir_fd=parent)
            promoted = False
            try:
                with descend(parent, [staging]) as stage, project_root(path.parent) as folder:
                    with file_fd(folder, path.name, info) as (fd, _), os.fdopen(os.dup(fd), "rb") as handle:
                        count, offset = central_layout(handle, info.st_size)
                        with zipfile.ZipFile(handle, "r", allowZip64=False) as archive:
                            members = archive.infolist()
                            layout(handle, members, count, offset)
                            reread, total = manifest_check(archive, members)
                            if reread != spec:
                                fail("MR_BUNDLE_CHANGED", "Manifest changed between audit and extraction.")
                            verify_files(archive, members, spec, stage)
                promote(parent, staging, name)
                promoted = True
            finally:
                if not promoted:
                    shutil.rmtree(staging, dir_fd=parent)
    return {"scene": spec["scene"], "kind": spec["kind"], "files": len(spec["files"]), "bytes": total,
            "extracted": output is not None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", type=Path, dest="source", required=True)
    parser.add_argument("--extract", type=Path, help="Optional new output directory; existing paths are never replaced.")
    args = parser.parse_args()
    result = {"schema": RECEIPT, "ok": False}
    try:
        ref_path(args.source.name)
        if args.extract is not None:
            ref_path(args.extract.name)
        result.update(process(args.source, args.extract), ok=True)
    except InventoryError as exc:
        result["error"] = {"code": exc.code, "message": str(exc)}
        if exc.path is not None:
            result["error"]["path"] = exc.path
    except FileExistsError:
        result["error"] = {"code": "MR_BUNDLE_EXISTS", "message": "The extraction destination already exists."}
    except (zipfile.BadZipFile, EOFError, RuntimeError, UnicodeError, ValueError):
        result["error"] = {"code": "MR_BUNDLE_FORMAT", "message": "Malformed ZIP or failed member CRC."}
    except OSError:
        result["error"] = {"code": "MR_BUNDLE_IO", "message": "Cannot read bundle or write extraction."}
    print(encode(result).decode("ascii"), end="")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
