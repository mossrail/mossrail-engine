"""Local no-overwrite publication of one explicitly approved staged package."""
import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets

from asset_inventory import InventoryError, file_fd, inode, project_root
from mossrail_document import Fault


LIMIT = 32 * 1024 * 1024
CHUNK = 64 * 1024
APPROVAL = "MR_CYCLE_APPROVAL"
OUTPUT = "MR_CYCLE_OUTPUT"
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def path_arg(value):
    try:
        raw = os.fspath(value)
        if type(raw) is not str or not raw or raw.rsplit("/", 1)[-1] in {"", ".", ".."} or not raw.isprintable():
            raise ValueError
        path = Path(raw)
        if ".." in path.parts or not path.name:
            raise ValueError
        return Path(os.path.abspath(path))
    except (TypeError, ValueError, OSError) as exc:
        raise Fault(OUTPUT, "Expected an explicit local file path without parent traversal.") from exc


def write_all(fd, data):
    view = memoryview(data)
    while view:
        n = os.write(fd, view)
        if n <= 0:
            raise OSError("Incomplete staged export write")
        view = view[n:]


def restat_parent(path, fd):
    with project_root(path) as named:
        if inode(os.fstat(named)) != inode(os.fstat(fd)):
            raise OSError("Export parent no longer matches the chosen directory")


def clean_temp(directory, name, fd):
    """Only unlink our own scratch inode; never unlink the destination."""
    try:
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    if inode(named) == inode(os.fstat(fd)):
        os.unlink(name, dir_fd=directory)


def publish(staged_package, explicit_output, approved_sha256):
    """Publish the exact digest locally; never perform network distribution."""
    if type(approved_sha256) is not str or SHA256.fullmatch(approved_sha256) is None:
        raise Fault(APPROVAL, "Supply the exact approved lowercase SHA-256.")
    source, output = path_arg(staged_package), path_arg(explicit_output)
    if not (os.name == "posix" and hasattr(os, "O_NOFOLLOW") and hasattr(os, "O_CLOEXEC")):
        raise Fault(OUTPUT, "Local export requires descriptor-relative publication support.")
    linked = False
    try:
        with project_root(output.parent) as destination:
            temporary = ".mossrail-cycle-" + secrets.token_hex(16) + ".tmp"
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
            staged = os.open(temporary, flags, mode=0o600, dir_fd=destination)
            try:
                digest = hashlib.sha256()
                with project_root(source.parent) as parent:
                    with file_fd(parent, source.name) as (read_fd, info):
                        if not 0 < info.st_size < LIMIT:
                            raise Fault(OUTPUT, "Staged package must be nonempty and smaller than 32 MiB.")
                        remaining = info.st_size
                        while remaining:
                            part = os.read(read_fd, min(remaining, CHUNK))
                            if not part:
                                raise OSError("Staged file changed while copying")
                            remaining -= len(part)
                            digest.update(part)
                            write_all(staged, part)
                    restat_parent(source.parent, parent)
                measured = digest.hexdigest()
                if not hmac.compare_digest(measured, approved_sha256):
                    raise Fault(APPROVAL, "Staged package does not match the exact approved SHA-256.")
                os.fchmod(staged, 0o600)
                os.fsync(staged)
                restat_parent(output.parent, destination)
                # Link the verified open inode, not an independently resolvable
                # scratch name. linkat fails atomically if the output exists,
                # including if it is a directory or a dangling symlink.
                os.link(f"/proc/self/fd/{staged}", output.name, dst_dir_fd=destination, follow_symlinks=True)
                linked = True
            finally:
                try:
                    clean_temp(destination, temporary, staged)
                finally:
                    os.close(staged)
            os.fsync(destination)
            restat_parent(output.parent, destination)
    except (OSError, InventoryError) as exc:
        message = ("Package publication may have completed, but durable output could not be confirmed."
                   if linked else "Cannot publish to the selected local output without replacing anything.")
        raise Fault(OUTPUT, message) from exc
    return {"sha256": measured, "bytes": info.st_size, "path": str(output), "distributed_to_network": False}
