"""Private, opt-in persistent cache for safe project index projections."""
import fcntl
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import stat

from scene_dependencies import strict_json

SCHEMA = "mossrail.project-index-cache/v1"
MAX_DISK_BYTES = 4 * 1024 * 1024
MAX_ENTRIES = 256
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
WRITE_NEW = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
BASE = ".mossrail"
LEAF = "project-index-cache-v1"
SNAPSHOT = "projection.cache"
LOCK = "lock"
KEY = "key"
PENDING = "pending"
HEADER = b"mossrail-index-v1\n"


def json_bytes(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def parser_fingerprint():
    """Invalidate the cache if projection code or its parsing dependencies change."""
    here = Path(__file__).resolve().parent
    hasher = hashlib.sha256()
    for name in ("mossrail_project_index.py", "mossrail_index_cache.py", "asset_inventory.py", "scene_dependencies.py"):
        hasher.update(name.encode("ascii"))
        hasher.update(b"\x00")
        hasher.update(hashlib.sha256((here / name).read_bytes()).digest())
    return hasher.hexdigest()


def directory(parent, name, private):
    try:
        os.mkdir(name, 0o700, dir_fd=parent)
    except FileExistsError:
        pass
    fd = os.open(name, DIR, dir_fd=parent)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & (0o077 if private else 0o022):
            raise PermissionError("unsafe cache directory ownership or mode")
    except Exception:
        os.close(fd)
        raise
    return fd


def private_regular(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid() and not info.st_mode & 0o077


def trusted_file(parent, name):
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    if not private_regular(info):
        raise PermissionError("not a private cache file")
    return info


def read_relative(parent, name, maximum):
    expected = trusted_file(parent, name)
    with os.fdopen(os.open(name, READ, dir_fd=parent), "rb") as handle:
        hit = os.fstat(handle.fileno())
        if not private_regular(hit) or (hit.st_dev, hit.st_ino) != (expected.st_dev, expected.st_ino):
            raise PermissionError("cache file changed during read")
        if hit.st_size > maximum:
            raise ValueError("oversized cache")
        raw = handle.read(maximum + 1)
        if len(raw) > maximum:
            raise ValueError("oversized cache")
        return raw


def exclusive(parent, name, data):
    fd = os.open(name, WRITE_NEW, 0o600, dir_fd=parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        os.unlink(name, dir_fd=parent)
        raise


def expected_missing(parent, name):
    try:
        trusted_file(parent, name)
    except FileNotFoundError:
        return True
    return False


class PersistentIndexCache:
    """One bounded HMAC-authenticated snapshot; never stores source document bytes."""
    def __init__(self, root):
        self.root = root
        self.directory = self.lock = None
        self.key = None
        self.records = {}
        self.current = {}
        self.current_bytes = 0
        self.hits = 0
        self.status = "unavailable"
        self.saved = False

    def __enter__(self):
        base = None
        try:
            self.parser = parser_fingerprint()
            root_info = os.fstat(self.root)
            self.identity = [root_info.st_dev, root_info.st_ino]
            base = directory(self.root, BASE, False)
            self.directory = directory(base, LEAF, True)
            self.lock = os.open(LOCK, os.O_CREAT | os.O_WRONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC,
                                0o600, dir_fd=self.directory)
            if not private_regular(os.fstat(self.lock)):
                raise PermissionError("invalid cache lock")
            try:
                fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self.status = "busy"
                return self
            # Do not replace links, a special file, hardlinks or public metadata.
            missing = expected_missing(self.directory, SNAPSHOT)
            if expected_missing(self.directory, KEY):
                if not missing:  # Pair is not trustworthy when its key vanished.
                    return self
                exclusive(self.directory, KEY, secrets.token_bytes(32))
                os.fsync(self.directory)
            key = read_relative(self.directory, KEY, 32)
            if len(key) != 32:
                return self
            self.key = key
            if missing:
                self.status = "cold"
            else:
                try:
                    payload = self.load()
                except (ValueError, UnicodeError, RecursionError):
                    self.status = "invalid"
                else:
                    if payload["identity"] == self.identity and payload["parser"] == self.parser:
                        self.records = payload["entries"]
                        self.status = "loaded"
                    else:
                        self.status = "invalid"
        except OSError:
            self.key = None
            self.records = {}
            self.status = "unavailable"
        except (ValueError, RecursionError):
            self.key = None
            self.records = {}
            self.status = "invalid"
        finally:
            if base is not None:
                os.close(base)
        return self

    def __exit__(self, *_):
        if self.lock is not None:
            os.close(self.lock)
        if self.directory is not None:
            os.close(self.directory)
        return False

    def load(self):
        raw = read_relative(self.directory, SNAPSHOT, MAX_DISK_BYTES)
        if not raw.startswith(HEADER) or len(raw) < len(HEADER) + 32:
            raise ValueError("cache framing")
        tag, data = raw[len(HEADER):len(HEADER)+32], raw[len(HEADER)+32:]
        actual = hmac.digest(self.key, HEADER + data, "sha256")
        if not hmac.compare_digest(actual, tag):
            raise ValueError("cache integrity")
        result = strict_json(data)
        if (not isinstance(result, dict) or set(result) != {"schema", "identity", "parser", "entries"}
                or result["schema"] != SCHEMA or not isinstance(result["entries"], dict)
                or len(result["entries"]) > MAX_ENTRIES):
            raise ValueError("cache schema")
        for item in result["entries"].values():
            if (not isinstance(item, list) or len(item) != 2 or not isinstance(item[0], str)
                    or len(item[0]) != 64 or not isinstance(item[1], list) or len(item[1]) != 3
                    or not isinstance(item[1][0], dict) or not isinstance(item[1][1], list)
                    or not isinstance(item[1][2], list)):
                raise ValueError("cache record shape")
        return result

    def get(self, source, revision):
        item = self.records.get(source)
        if item is None or item[0] != revision:
            return None
        self.hits += 1
        return item[1]

    def remember(self, source, revision, projection):
        if self.key is None:
            return
        row = [revision, list(projection)]
        charge = len(json_bytes(source)) + len(json_bytes(row)) + 4
        if (len(self.current) < MAX_ENTRIES and charge < MAX_DISK_BYTES
                and self.current_bytes + charge <= MAX_DISK_BYTES - 1024):
            self.current[source] = row
            self.current_bytes += charge

    def commit(self):
        if self.key is None or self.status == "loaded" and self.records == self.current:
            return
        try:
            data = json_bytes({"schema": SCHEMA, "identity": self.identity, "parser": self.parser,
                               "entries": self.current})
            raw = HEADER + hmac.digest(self.key, HEADER + data, "sha256") + data
            if len(raw) > MAX_DISK_BYTES:
                return
            if not expected_missing(self.directory, PENDING):
                os.unlink(PENDING, dir_fd=self.directory)
            expected_missing(self.directory, SNAPSHOT)
            exclusive(self.directory, PENDING, raw)
            try:
                os.replace(PENDING, SNAPSHOT, src_dir_fd=self.directory, dst_dir_fd=self.directory)
                self.saved = True
                os.fsync(self.directory)
            finally:
                try:
                    os.unlink(PENDING, dir_fd=self.directory)
                except FileNotFoundError:
                    pass
        except OSError:
            pass  # Caching failure must not block otherwise valid cold indexing.

    def report(self):
        return {"status": self.status, "hits": self.hits, "saved": self.saved}
