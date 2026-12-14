#!/usr/bin/env python3
"""Prepare a private, unselected approval epoch on the trusted local host.

An epoch that did not produce a successful command exit is not eligible
for cutover. There is no active epoch selector and this tool never reads
the old epoch or touches its processes.
"""
from contextlib import ExitStack
import json
import os
import secrets
import stat
import sys

from asset_inventory import InventoryError, project_root


KEY_BYTES = 48
STAGING_INBOX = ".inbox-preparing"
DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
CREATE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


class EpochError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, explanation):
    if not condition:
        raise EpochError(code, explanation)


def _owned_directory(fd, exact=False):
    info = os.fstat(fd)
    mode = stat.S_IMODE(info.st_mode)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not mode & 0o077 and (not exact or mode == 0o700),
            "MR_APPROVAL_EPOCH_UNSAFE", "Use a private operator-owned directory.")
    return info.st_dev, info.st_ino


def _child(parent_fd, name, stack):
    os.mkdir(name, mode=0o700, dir_fd=parent_fd)
    fd = os.open(name, DIR_FLAGS, dir_fd=parent_fd)
    stack.callback(os.close, fd)
    os.fchmod(fd, 0o700)
    _owned_directory(fd, exact=True)
    return fd


def _write_key(epoch_fd):
    # O_EXCL + O_NOFOLLOW: never replace another file or use a link.
    fd = os.open("key", CREATE_FLAGS, mode=0o600, dir_fd=epoch_fd)
    try:
        os.fchmod(fd, 0o600)
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600,
                "MR_APPROVAL_EPOCH_UNSAFE", "Cannot create a private approval key.")
        remaining = memoryview(secrets.token_bytes(KEY_BYTES))
        while remaining:
            written = os.write(fd, remaining)
            if written <= 0:
                raise OSError("Write did not advance")
            remaining = remaining[written:]
        os.fsync(fd)
    finally:
        os.close(fd)


def prepare_epoch(target):
    """Create one new epoch. A successful result is preparation, not activation."""
    require(os.name == "posix" and all(hasattr(os, flag) for flag in (
        "O_DIRECTORY", "O_NOFOLLOW", "O_CLOEXEC", "geteuid", "fchmod")),
        "MR_APPROVAL_EPOCH_UNSUPPORTED", "Approval epoch preparation requires a local POSIX filesystem.")
    target = os.fspath(target)
    require(isinstance(target, str) and target.startswith("/") and "\x00" not in target
            and all(piece not in {"", ".", ".."} for piece in target[1:].split("/")),
            "MR_APPROVAL_EPOCH_PATH", "Provide a normalized, absolute path for a new epoch.")
    parent, name = os.path.split(target)
    reserved = False
    try:
        with ExitStack() as stack:
            parent_fd = stack.enter_context(project_root(parent))
            parent_identity = _owned_directory(parent_fd, exact=True)
            try:
                os.mkdir(name, mode=0o700, dir_fd=parent_fd)
            except FileExistsError:
                raise EpochError("MR_APPROVAL_EPOCH_EXISTS", "The epoch path already exists; choose a different path.") from None
            reserved = True
            epoch_fd = os.open(name, DIR_FLAGS, dir_fd=parent_fd)
            stack.callback(os.close, epoch_fd)
            os.fchmod(epoch_fd, 0o700)
            epoch_identity = _owned_directory(epoch_fd, exact=True)
            inbox_fd = _child(epoch_fd, STAGING_INBOX, stack)
            for slot in ("receipts", "used"):
                os.fsync(_child(inbox_fd, slot, stack))
            os.fsync(inbox_fd)
            _write_key(epoch_fd)
            os.fsync(epoch_fd)
            # No public inbox exists until the complete private layout is
            # built. New root is private and no other host code may access it
            # during staging. Sessions never receive the staging pathname.
            os.rename(STAGING_INBOX, "inbox", src_dir_fd=epoch_fd, dst_dir_fd=epoch_fd)
            os.fsync(epoch_fd)
            os.fsync(parent_fd)
            with project_root(target) as live_fd, project_root(parent) as live_parent:
                require(_owned_directory(live_fd, exact=True) == epoch_identity
                        and _owned_directory(live_parent, exact=True) == parent_identity,
                        "MR_APPROVAL_EPOCH_INCOMPLETE",
                        "Storage moved during preparation. Do not use this epoch.")
    except (OSError, InventoryError):
        if reserved:
            raise EpochError("MR_APPROVAL_EPOCH_INCOMPLETE",
                             "Preparation did not complete. Do not use or reuse this path.") from None
        raise EpochError("MR_APPROVAL_EPOCH_PARENT",
                         "Cannot safely open or write to the selected parent directory.") from None
    return {"status": "prepared", "active": False, "epoch": target,
            "approval_inbox": target + "/inbox", "approval_key": target + "/key"}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        require(len(argv) == 1, "MR_APPROVAL_EPOCH_USAGE", "Usage: mossrail_approval_epoch.py NEW_ABSOLUTE_DIR")
        result = prepare_epoch(argv[0])
    except EpochError as error:
        print(json.dumps({"status": "error", "code": error.code, "message": str(error)}))
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
