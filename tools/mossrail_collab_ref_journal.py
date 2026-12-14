"""Bounded external storage for host-selected Git ref transaction records.

No authorization or Git logic belongs here. Cooperating users share one
private, pre-provisioned journal directory and a nonblocking process lock.
"""
from contextlib import ExitStack, contextmanager
import ctypes
import errno
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys

from asset_inventory import InventoryError, file_fd, inode, project_root, snapshot
from mossrail_collab_git import ReviewError, need, sha256
from mossrail_document import Fault, decode

MAX_RECORD_BYTES = 64 * 1024
MAX_RECORDS = 1024
MAX_STAGING = 16
TXID = re.compile(r"[a-f0-9]{64}\Z")
RECORD = re.compile(r"([a-f0-9]{64})\.(intent|outcome)\.json\Z")
STAGE = re.compile(r"\.tmp-[a-f0-9]{32}\Z")
PHASES = {"intent", "outcome"}
LOCK_NAME = ".lock"
PREFIX = "MR_COLLAB_REF_JOURNAL"
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
CREATE = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def code(suffix):
    return PREFIX + "_" + suffix


def tx_name(txid, phase):
    need(type(txid) is str and TXID.fullmatch(txid) and type(phase) is str and phase in PHASES,
         code("REQUEST"), "Expected a full lowercase transaction digest and intent or outcome phase.")
    return txid + "." + phase + ".json"


def private(info, *, directory=False):
    right_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    need(right_type and info.st_uid == os.geteuid() and not info.st_mode & 0o077, code("UNSAFE"),
         "Journal storage must be private, operator-owned and free of links.")


def named_info(directory, name):
    return os.stat(name, dir_fd=directory, follow_symlinks=False)


def is_same_file(directory, name, fd):
    try:
        return snapshot(named_info(directory, name)) == snapshot(os.fstat(fd))
    except FileNotFoundError:
        return False


def encode_record(payload):
    need(type(payload) is dict, code("RECORD"), "Journal records must be objects.")
    encoder = json.JSONEncoder(sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    value = bytearray()
    try:
        for piece in encoder.iterencode(payload):
            need(len(value) + len(piece) + 1 <= MAX_RECORD_BYTES, code("LIMIT"),
                 "Journal record exceeds its byte budget.")
            value.extend(piece.encode("ascii"))
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ReviewError(code("RECORD"), "Journal record is not valid, bounded JSON.") from exc
    value.append(10)
    try:
        need(decode(value) == payload, code("RECORD"), "Journal record is not one JSON object.")
    except (Fault, ValueError, TypeError, RecursionError) as exc:
        raise ReviewError(code("RECORD"), "Journal record is not valid, bounded JSON.") from exc
    return bytes(value)


def load_record(directory, name):
    try:
        before = named_info(directory, name)
    except FileNotFoundError:
        return None
    try:
        with file_fd(directory, name, before) as (fd, info):
            private(info)
            need(0 < info.st_size <= MAX_RECORD_BYTES, code("LIMIT"),
                 "Journal record has an invalid byte size.")
            raw = bytearray()
            while len(raw) < info.st_size:
                piece = os.read(fd, info.st_size - len(raw))
                need(piece, code("RECORD"), "Journal record changed during reading.")
                raw.extend(piece)
            result = decode(raw)
            need(type(result) is dict, code("RECORD"), "Journal record must contain one JSON object.")
            return result
    except (InventoryError, OSError, Fault) as exc:
        raise ReviewError(code("RECORD"), "Cannot read a safe, stable journal record.") from exc


def rename_noreplace(directory, source, target):
    # Linux supplies atomic publish without an overwrite or a temporary
    # multiply-linked record. On other platforms fail before publishing.
    if sys.platform != "linux":
        raise ReviewError(code("PLATFORM"), "Atomic journal publish requires Linux renameat2 support.")
    try:
        libc = ctypes.CDLL(None, use_errno=True)
        rename = libc.renameat2
    except (OSError, AttributeError) as exc:
        raise ReviewError(code("PLATFORM"), "Atomic journal publish requires Linux renameat2 support.") from exc
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(directory, source.encode("ascii"), directory, target.encode("ascii"), 1) != 0:
        error = ctypes.get_errno()
        if error == errno.EEXIST:
            raise ReviewError(code("EXISTS"), "This journal phase is immutable and already exists.")
        if error in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
            raise ReviewError(code("PLATFORM"), "This filesystem does not support atomic no-replace journal publish.")
        raise ReviewError(code("WRITE"), "Cannot publish a journal record atomically.")


def stage_bytes(fd, raw):
    remaining = memoryview(raw)
    while remaining:
        wrote = os.write(fd, remaining)
        need(wrote > 0, code("WRITE"), "Cannot stage a journal record.")
        remaining = remaining[wrote:]
    os.fsync(fd)


def get_lock(directory):
    try:
        initial = named_info(directory, LOCK_NAME)
    except FileNotFoundError:
        initial = None
    if initial is not None:
        private(initial)
    created = False
    try:
        lock = os.open(LOCK_NAME, CREATE, 0o600, dir_fd=directory)
        created = True
    except FileExistsError:
        lock = os.open(LOCK_NAME, os.O_RDWR | READ, dir_fd=directory)
    try:
        descriptor = os.fstat(lock)
        private(descriptor)
        need(descriptor.st_size == 0 and is_same_file(directory, LOCK_NAME, lock),
             code("UNSAFE"), "Journal lock is not a stable empty private file.")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ReviewError(code("BUSY"), "Another local process holds the journal lock.") from exc
        need(is_same_file(directory, LOCK_NAME, lock), code("UNSAFE"), "Journal lock changed during acquisition.")
        if created:
            os.fsync(lock)
            os.fsync(directory)
        return lock
    except BaseException:
        os.close(lock)
        raise


def scan(directory, lock):
    records, abandoned, seen_lock = set(), [], False
    with os.scandir(directory) as entries:
        for i, entry in enumerate(entries, 1):
            need(i <= MAX_RECORDS + MAX_STAGING + 1, code("LIMIT"), "Journal directory exceeds its entry budget.")
            name = entry.name
            before = named_info(directory, name)
            private(before)
            if name == LOCK_NAME:
                seen_lock = True
                need(before.st_size == 0 and (lock is None or snapshot(before) == snapshot(os.fstat(lock))),
                     code("UNSAFE"), "Journal lock identity changed.")
            elif RECORD.fullmatch(name):
                need(0 < before.st_size <= MAX_RECORD_BYTES, code("LIMIT"), "Journal record has an invalid byte size.")
                records.add(name)
                need(len(records) <= MAX_RECORDS, code("LIMIT"), "Journal record count exceeds its budget.")
            elif STAGE.fullmatch(name):
                need(before.st_size <= MAX_RECORD_BYTES and len(abandoned) < MAX_STAGING, code("LIMIT"),
                     "Journal staging has exceeded its byte or entry budget.")
                abandoned.append((name, snapshot(before)))
            else:
                raise ReviewError(code("UNSAFE"), "Journal directory contains an unexpected file.")
    need(seen_lock or (lock is None and not records and not abandoned), code("UNSAFE"),
         "Journal lock disappeared.")
    if lock is None:
        return records
    # A stage file is not a record until atomic publish. Only private stage
    # files seen under the same lock may be removed after an interrupted run.
    for name, before in abandoned:
        need(snapshot(named_info(directory, name)) == before, code("UNSAFE"), "Journal stage file changed.")
        os.unlink(name, dir_fd=directory)
    if abandoned:
        os.fsync(directory)
    return records


class Journal:
    def __init__(self, directory, lock, path, records):
        self._directory = directory
        self._lock = lock
        self._path = path
        self._records = records
        self.identity = directory_identity(directory)

    def _active(self):
        need(self._directory is not None and
             (self._lock is None or is_same_file(self._directory, LOCK_NAME, self._lock)),
             code("UNSAFE"), "Journal is closed or its lock changed.")
        return self._directory

    def get(self, txid, phase):
        directory = self._active()
        name = tx_name(txid, phase)
        value = load_record(directory, name)
        need((name in self._records) == (value is not None), code("UNSAFE"),
             "Journal records changed outside the locked storage.")
        return value

    def put(self, txid, phase, payload):
        directory = self._active()
        need(self._lock is not None, code("READ_ONLY"), "Read-only journal inspection cannot write.")
        name = tx_name(txid, phase)
        need(name not in self._records, code("EXISTS"), "This journal phase is immutable and already exists.")
        if phase == "intent":
            pending = sum(name.endswith(".intent.json") and
                          name.removesuffix(".intent.json") + ".outcome.json" not in self._records
                          for name in self._records)
            needed = pending + 2
        else:
            need(tx_name(txid, "intent") in self._records, code("RECORD"),
                 "An outcome requires its corresponding durable intent.")
            needed = 1
        need(len(self._records) + needed <= MAX_RECORDS, code("LIMIT"),
             "Journal is full; retain the records and rotate to a new private journal.")
        raw = encode_record(payload)
        stage = ".tmp-" + secrets.token_hex(16)
        fd = None
        try:
            with project_root(self._path) as current:
                need(inode(os.fstat(current)) == inode(os.fstat(directory)), code("UNSAFE"),
                     "Journal directory moved during the locked operation.")
            fd = os.open(stage, CREATE, 0o600, dir_fd=directory)
            private(os.fstat(fd))
            stage_bytes(fd, raw)
            self._active()
            need(is_same_file(directory, stage, fd), code("UNSAFE"), "Journal stage file changed.")
            rename_noreplace(directory, stage, name)
            self._records.add(name)
            try:
                os.fsync(directory)
            except OSError as exc:
                raise ReviewError(code("DURABILITY"),
                                  "Journal record was published but sync failed; inspect it before retrying.") from exc
        except (OSError, InventoryError) as exc:
            raise ReviewError(code("WRITE"), "Cannot write a private journal record safely.") from exc
        finally:
            if fd is not None:
                try:
                    if is_same_file(directory, stage, fd):
                        os.unlink(stage, dir_fd=directory)
                except OSError:
                    # A private bounded leftover can be cleaned under the
                    # next writer lock; never obscure the publish failure.
                    pass
                finally:
                    os.close(fd)


def directory_identity(directory):
    dev, ino = inode(os.fstat(directory))
    canonical = json.dumps({"device": dev, "inode": ino}, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("ascii"))


def contains_ancestor(child, possible):
    wanted = inode(os.fstat(possible))
    flags = READ | os.O_DIRECTORY
    current = os.dup(child)
    try:
        for _ in range(256):
            here = inode(os.fstat(current))
            if here == wanted:
                return True
            parent = os.open("..", flags, dir_fd=current)
            os.close(current)
            current = parent
            if inode(os.fstat(current)) == here:
                return False
        raise ReviewError(code("LIMIT"), "Journal directory ancestry exceeds the traversal limit.")
    finally:
        os.close(current)


@contextmanager
def external_directory(path, repo):
    with ExitStack() as stack:
        try:
            target, root_path = Path(path), Path(repo)
            need(target.is_absolute() and ".." not in target.parts and ".." not in root_path.parts,
                 code("UNSAFE"), "Use an absolute external journal path without parent traversal.")
            # POSIX Path may preserve a double-slash anchor; Linux resolves it
            # to the same root. Compare lexical path and physical ancestry.
            target = Path("/" + os.path.abspath(target).lstrip("/"))
            root_path = Path("/" + os.path.abspath(root_path).lstrip("/"))
            need(not target.is_relative_to(root_path) and not root_path.is_relative_to(target),
                 code("UNSAFE"), "The journal and repository directories must be disjoint.")
            directory = stack.enter_context(project_root(target))
            git = stack.enter_context(project_root(root_path))
            private(os.fstat(directory), directory=True)
            need(not contains_ancestor(directory, git) and not contains_ancestor(git, directory), code("UNSAFE"),
                 "The journal and repository directories must be disjoint.")
        except (OSError, InventoryError, TypeError, ValueError) as exc:
            raise ReviewError(code("UNSAFE"), "Cannot open the private external journal safely.") from exc
        yield target, directory


def identify_journal(path, repo):
    """Identify the exact operator-selected directory without creating a lock."""
    with external_directory(path, repo) as (_, directory):
        return directory_identity(directory)


@contextmanager
def open_journal(path, repo, *, read_only=False):
    """Open stable record reads; writers acquire the journal's exclusive lock."""
    need(type(read_only) is bool, code("REQUEST"), "Select read-only or locked journal mode.")
    with external_directory(path, repo) as (target, directory):
        lock = None
        journal = None
        try:
            try:
                if not read_only:
                    lock = get_lock(directory)
                journal = Journal(directory, lock, target, scan(directory, lock))
            except (OSError, InventoryError) as exc:
                raise ReviewError(code("UNSAFE"), "Cannot scan and lock the private external journal safely.") from exc
            yield journal
        finally:
            if journal is not None:
                journal._directory = None
            if lock is not None:
                os.close(lock)
