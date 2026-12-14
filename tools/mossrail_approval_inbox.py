"""Trusted-host receipt lookup and durable, one-use approval consumption.

The operator provisions an inbox outside the project and controls its parent
path, local filesystem, UID, and both subdirectories. This reader neither
issues approvals nor stores their verification key. HMAC and expiry checks
are always the access policy's job, before invoking a bound nonce consumer.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import hashlib
import hmac
import os
import stat
import time

try:
    import fcntl
except ImportError:  # Non-POSIX: opening an inbox fails closed.
    fcntl = None

from asset_inventory import InventoryError, project_root
from mossrail_access_policy import (
    APPROVAL_SECONDS, HEX32, HEX64, RECEIPT_SCHEMA, WRITES, canonical, identifier, request_digest,
)
from mossrail_document import Fault, decode

MAX_RECEIPT_BYTES = 4096
MAX_ACTIVE_RECEIPTS = 256
MAX_USED_NONCES = 8192
MAX_MAINTENANCE_ENTRIES = 1024
LOCK_TIMEOUT_SECONDS = 2.0
RECEIPT_FIELDS = {"schema", "project", "actor", "method", "request_sha256",
                  "issued_at", "expires_at", "nonce", "hmac_sha256"}
DIR_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
CREATE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)


class InboxError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise InboxError(code, message)


def exact_address(project, actor, method, params):
    require(identifier(project) and identifier(actor) and isinstance(method, str) and method in WRITES,
            "MR_APPROVAL_INBOX_REQUEST", "Approval lookup requires a known project, actor and write tool.")
    return (project, actor, method, request_digest(method, params))


def entry_name(address):
    return hashlib.sha256(canonical(address)).hexdigest() + ".json"


def receipt_filename(project, actor, method, params):
    """Name for an operator-provisioned receipt under receipts/."""
    return entry_name(exact_address(project, actor, method, params))


def private_info(fd, directory):
    info = os.fstat(fd)
    verified_type = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    require(verified_type and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
            "MR_APPROVAL_INBOX_UNSAFE", "Approval storage must be owned by the operator and not shared.")
    return info


def snapshot(info):
    return info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class ApprovalEntry:
    """Associated receipt data and the one-use callback for access verification."""

    def __init__(self, inbox, epoch, name, raw, nonce):
        self._inbox, self._epoch, self._name, self._raw, self._nonce = inbox, epoch, name, raw, nonce

    @property
    def receipt(self):
        # A caller cannot mutate the bytes bound to consume().
        return decode(self._raw)

    def consume(self, nonce):
        if not identifier(nonce, HEX32) or not hmac.compare_digest(nonce, self._nonce):
            return False
        return self._inbox._consume(self._epoch, self._name, self._raw, nonce)


class ApprovalInbox:
    """Descriptor-anchored trusted local inbox; must be used as a context manager."""

    def __init__(self, path, *, clock=time.time):
        self.path = path
        self._clock = clock
        self._stack = None
        self._epoch = None

    def __enter__(self):
        require(self._stack is None, "MR_APPROVAL_INBOX_STATE", "Approval inbox is already open.")
        require(os.name == "posix" and fcntl is not None and all(hasattr(os, flag) for flag in ("O_NOFOLLOW", "O_DIRECTORY", "O_NONBLOCK", "geteuid")),
                "MR_APPROVAL_INBOX_UNSUPPORTED", "Requires descriptor-relative no-follow operations.")
        try:
            with ExitStack() as pending:
                root = pending.enter_context(project_root(self.path))
                private_info(root, True)
                receipts = os.open("receipts", DIR_FLAGS, dir_fd=root)
                pending.callback(os.close, receipts)
                private_info(receipts, True)
                used = os.open("used", DIR_FLAGS, dir_fd=root)
                pending.callback(os.close, used)
                private_info(used, True)
                self._root, self._receipts, self._used = root, receipts, used
                self._stack = pending.pop_all()
                self._epoch = object()
        except (OSError, InventoryError) as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Cannot open pre-provisioned private approval storage.") from e
        return self

    def __exit__(self, *error):
        self._epoch = None
        stack, self._stack = self._stack, None
        if stack is not None:
            stack.close()

    def _open_check(self, epoch):
        require(epoch is not None and epoch is self._epoch,
                "MR_APPROVAL_INBOX_STATE", "Approval inbox or lookup session is no longer open.")
        # Refuse replacement/permissive directories, including during a
        # long-lived session. The trusted operator must not delete tombstones.
        root = private_info(self._root, True)
        try:
            with project_root(self.path) as live:
                check = private_info(live, True)
        except (OSError, InventoryError) as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Approval storage changed during the session.") from e
        require((root.st_dev,root.st_ino) == (check.st_dev,check.st_ino),
                "MR_APPROVAL_INBOX_UNSAFE", "Approval storage changed during the session.")
        for name, fd in (("receipts", self._receipts), ("used", self._used)):
            actual = private_info(fd, True)
            try:
                linked = os.stat(name, dir_fd=self._root, follow_symlinks=False)
            except OSError as e:
                raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Approval storage changed during the session.") from e
            require((linked.st_dev, linked.st_ino) == (actual.st_dev, actual.st_ino) and
                    actual.st_dev == root.st_dev,
                    "MR_APPROVAL_INBOX_UNSAFE", "Approval storage changed or is split across filesystems.")

    @contextmanager
    def _locked(self, epoch):
        self._open_check(epoch)
        # A fresh open file description also serializes threads sharing this
        # ApprovalInbox. Lock the directory inode itself; no lockfile to unlink.
        try:
            fd = os.open(".", DIR_FLAGS, dir_fd=self._root)
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Cannot open approval storage lock.") from e
        try:
            deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
            while True:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise InboxError("MR_APPROVAL_INBOX_BUSY", "Approval storage is busy; retry later.") from None
                    time.sleep(0.01)
                except OSError as e:
                    raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Cannot lock approval storage.") from e
            self._open_check(epoch)
            yield
        finally:
            os.close(fd)

    @staticmethod
    def _names(directory, limit):
        # Iterate only to the limit plus one. A legacy overfull inbox does
        # not trigger unbounded reads, allocation or cleanup.
        try:
            with os.scandir(directory) as entries:
                result = []
                for entry in entries:
                    require(len(result) < limit, "MR_APPROVAL_INBOX_LIMIT",
                            "Approval storage exceeds its entry budget.")
                    result.append(entry.name)
                return result
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Cannot inspect approval storage.") from e

    def _load(self, name):
        try:
            fd = os.open(name, READ_FLAGS, dir_fd=self._receipts)
        except FileNotFoundError:
            return None
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Cannot open an approval receipt safely.") from e
        try:
            info = private_info(fd, False)
            require(0 < info.st_size <= MAX_RECEIPT_BYTES,
                    "MR_APPROVAL_INBOX_LIMIT", "Approval receipt exceeds its byte budget or is empty.")
            buffer = bytearray()
            while len(buffer) <= MAX_RECEIPT_BYTES:
                part = os.read(fd, MAX_RECEIPT_BYTES + 1 - len(buffer))
                if not part:
                    break
                buffer.extend(part)
            after = os.stat(name, dir_fd=self._receipts, follow_symlinks=False)
            require(len(buffer) == info.st_size and snapshot(info) == snapshot(os.fstat(fd)) == snapshot(after),
                    "MR_APPROVAL_INBOX_UNSAFE", "Approval receipt changed while reading.")
            return bytes(buffer)
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_UNSAFE", "Approval receipt changed or could not be read.") from e
        finally:
            os.close(fd)

    def lookup(self, project, actor, method, params):
        """Find a provisioned receipt for this exact request, or return None."""
        requested = exact_address(project, actor, method, params)
        name = entry_name(requested)
        with self._locked(self._epoch):
            self._names(self._receipts, MAX_ACTIVE_RECEIPTS)
            raw = self._load(name)
        if raw is None:
            return None
        receipt, actual = self._decode_entry(name, raw)
        require(actual == requested, "MR_APPROVAL_INBOX_INVALID", "Approval receipt is for a different request.")
        return ApprovalEntry(self, self._epoch, name, raw, receipt["nonce"])

    @staticmethod
    def _decode_entry(name, raw):
        try:
            receipt = decode(raw)
        except Fault as e:
            raise InboxError("MR_APPROVAL_INBOX_INVALID", "Invalid approval receipt JSON.") from e
        require(type(receipt) is dict and receipt.keys() == RECEIPT_FIELDS and receipt["schema"] == RECEIPT_SCHEMA
                and identifier(receipt["nonce"], HEX32) and identifier(receipt["hmac_sha256"], HEX64)
                and type(receipt["issued_at"]) is int and type(receipt["expires_at"]) is int,
                "MR_APPROVAL_INBOX_INVALID", "Invalid approval receipt envelope.")
        project, actor, method, digest = address = tuple(
            receipt[key] for key in ("project", "actor", "method", "request_sha256"))
        issued, expires = receipt["issued_at"], receipt["expires_at"]
        require(identifier(project) and identifier(actor) and isinstance(method, str) and method in WRITES
                and identifier(digest, HEX64) and entry_name(address) == name
                and 0 <= issued < expires <= min(issued + APPROVAL_SECONDS, 2**63 - 1),
                "MR_APPROVAL_INBOX_INVALID", "Invalid approval receipt address or lifetime.")
        return receipt, address

    def install_receipt(self, receipt):
        """Trusted host only: persist an already signed receipt without replacement."""
        require(type(receipt) is dict and receipt.keys() == RECEIPT_FIELDS,
                "MR_APPROVAL_INBOX_INVALID", "Invalid approval receipt envelope.")
        raw = canonical(receipt)
        require(0 < len(raw) <= MAX_RECEIPT_BYTES,
                "MR_APPROVAL_INBOX_LIMIT", "Approval receipt exceeds its byte budget.")
        name = entry_name(tuple(receipt[key] for key in ("project", "actor", "method", "request_sha256")))
        self._decode_entry(name, raw)
        with self._locked(self._epoch):
            require(len(self._names(self._receipts, MAX_ACTIVE_RECEIPTS)) < MAX_ACTIVE_RECEIPTS,
                    "MR_APPROVAL_INBOX_LIMIT", "Approval receipt slots are full.")
            require(len(self._names(self._used, MAX_USED_NONCES)) < MAX_USED_NONCES,
                    "MR_APPROVAL_INBOX_LIMIT", "Approval nonce storage is full; rotate the inbox and key.")
            try:
                fd = os.open(name, CREATE_FLAGS, mode=0o600, dir_fd=self._receipts)
            except FileExistsError as e:
                raise InboxError("MR_APPROVAL_INBOX_EXISTS", "An approval receipt already exists for this request.") from e
            except OSError as e:
                raise InboxError("MR_APPROVAL_INBOX_COMMIT", "Cannot reserve approval receipt slot.") from e
            try:
                private_info(fd, False)
                remaining = memoryview(raw)
                while remaining:
                    written = os.write(fd, remaining)
                    if written <= 0:
                        raise OSError("Could not write receipt")
                    remaining = remaining[written:]
                os.fsync(fd)
                os.fsync(self._receipts)
                os.fsync(self._root)
            except OSError as e:
                # An interrupted or failed write is never reported as installed.
                # The operator may need to inspect/remove that receipt offline.
                raise InboxError("MR_APPROVAL_INBOX_COMMIT", "Approval receipt could not be made durable.") from e
            finally:
                os.close(fd)
        return name

    def prune_expired_receipts(self, *, dry_run=True, now=None):
        """Trusted host only: prune expired, well-formed receipts; never touch used/."""
        now = int(self._clock()) if now is None else now
        require(type(dry_run) is bool and type(now) is int and 0 <= now < 2**63,
                "MR_APPROVAL_INBOX_REQUEST", "Invalid operator maintenance arguments.")
        with self._locked(self._epoch):
            names = self._names(self._receipts, MAX_MAINTENANCE_ENTRIES)
            expired = []
            for name in names:
                raw = self._load(name)
                require(raw is not None, "MR_APPROVAL_INBOX_UNSAFE", "Approval receipt changed during maintenance.")
                receipt, _ = self._decode_entry(name, raw)
                if receipt["expires_at"] <= now:
                    expired.append(name)
            if expired and not dry_run:
                try:
                    for name in expired:
                        os.unlink(name, dir_fd=self._receipts)
                    os.fsync(self._receipts)
                    os.fsync(self._root)
                except OSError as e:
                    raise InboxError("MR_APPROVAL_INBOX_COMMIT",
                                     "Receipt maintenance could not be completed; inspect and retry.") from e
            return {"dry_run": dry_run, "examined": len(names), "expired": len(expired),
                    "removed": 0 if dry_run else len(expired)}

    def _consume(self, epoch, receipt_name, expected, nonce):
        with self._locked(epoch):
            return self._consume_locked(epoch, receipt_name, expected, nonce)

    def _consume_locked(self, epoch, receipt_name, expected, nonce):
        self._names(self._receipts, MAX_ACTIVE_RECEIPTS)
        current = self._load(receipt_name)
        if current is None or not hmac.compare_digest(expected, current):
            return False
        existing = self._names(self._used, MAX_USED_NONCES)
        if nonce + ".used" in existing:
            return False
        require(len(existing) < MAX_USED_NONCES, "MR_APPROVAL_INBOX_LIMIT",
                "Approval nonce storage is full; rotate the inbox and key.")
        # The policy verified the signature before calling us. Check the
        # bound envelope's lifetime again *after* waiting for this lock and
        # counting slots, so contention cannot reserve an expired approval.
        receipt, _ = self._decode_entry(receipt_name, current)
        require(receipt["issued_at"] <= int(self._clock()) < receipt["expires_at"],
                "MR_APPROVAL_INBOX_EXPIRED", "Approval is no longer within its validity window.")
        try:
            fd = os.open(nonce + ".used", CREATE_FLAGS, mode=0o600, dir_fd=self._used)
        except FileExistsError:
            return False
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_COMMIT", "Cannot reserve approval consumption.") from e
        try:
            # Existence, including an empty marker left by a failed attempt,
            # denies every later attempt. Never delete or overwrite a marker.
            private_info(fd, False)
            os.fsync(fd)
            os.fsync(self._used)
            os.fsync(self._root)
            self._open_check(epoch)
            last = self._load(receipt_name)
            if last is None or not hmac.compare_digest(expected,last):
                return False
        except OSError as e:
            raise InboxError("MR_APPROVAL_INBOX_COMMIT", "Approval consumption could not be made durable.") from e
        finally:
            os.close(fd)
        return True
