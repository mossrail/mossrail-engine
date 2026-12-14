"""Private local cache of content-checked asset import outputs."""
import base64
import binascii
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_document import Fault, decode, fail, write_new

KEY = re.compile(r"[0-9a-f]{64}\Z")
SUFFIX = re.compile(r"\.?[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
MAX_DECODED = 16 * 1024 * 1024
MAX_ENVELOPE = 24 * 1024 * 1024
MAX_META = 64 * 1024
MAX_ARTIFACTS = 32
LOCK = ".cache.lock"
FLAGS = os.O_RDWR | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW


def require(ok, code, message):
    if not ok:
        fail("MR_ASSET_CACHE_" + code, message)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value, problem):
    try:
        return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"),
                          sort_keys=True).encode("ascii")
    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
        raise Fault("MR_ASSET_CACHE_" + problem, "Invalid cache result data.") from exc


def filename(key):
    require(type(key) is str and KEY.fullmatch(key), "KEY", "Expected an exact lowercase SHA-256 cache key.")
    return key + ".json"


def valid_suffix(suffix):
    return (type(suffix) is str and SUFFIX.fullmatch(suffix) is not None
            and not suffix.endswith(".") and ".." not in suffix)


def envelope(key, result):
    require(type(result) is dict and result.keys() == {"artifacts", "meta"}
            and type(result["artifacts"]) is dict and type(result["meta"]) is dict
            and len(result["artifacts"]) <= MAX_ARTIFACTS,
            "SCHEMA", "Expected bounded binary artifacts and JSON cache metadata.")
    artifacts = result["artifacts"]
    require(all(valid_suffix(suffix) and type(data) is bytes for suffix, data in artifacts.items())
            and len({suffix.casefold() for suffix in artifacts}) == len(artifacts),
            "SCHEMA", "Cache artifacts require unique safe suffixes and bytes.")
    require(sum(map(len, artifacts.values())) <= MAX_DECODED
            and len(canonical(result["meta"], "SCHEMA")) <= MAX_META,
            "LIMIT", "Cache result exceeds its byte budget.")
    body = {"version": 1, "key": key, "meta": result["meta"],
            "artifacts": {suffix: {"sha256": sha(data), "data": base64.b64encode(data).decode("ascii")}
                          for suffix, data in artifacts.items()}}
    data = canonical({**body, "sha256": sha(canonical(body, "SCHEMA"))}, "SCHEMA")
    require(len(data) <= MAX_ENVELOPE, "LIMIT", "Serialized cache entry exceeds its byte budget.")
    return data


def checked(key, raw):
    try:
        doc = decode(raw)
    except Fault as exc:
        raise Fault("MR_ASSET_CACHE_CORRUPT", "Cache entry is not valid JSON.") from exc
    require(type(doc) is dict and doc.keys() == {"version", "key", "meta", "artifacts", "sha256"}
            and type(doc["version"]) is int and doc["version"] == 1 and doc["key"] == key
            and type(doc["meta"]) is dict and type(doc["artifacts"]) is dict
            and len(doc["artifacts"]) <= MAX_ARTIFACTS,
            "CORRUPT", "Cache entry has the wrong format, version or key.")
    digest = doc.pop("sha256")
    require(type(digest) is str and digest == sha(canonical(doc, "CORRUPT"))
            and len(canonical(doc["meta"], "CORRUPT")) <= MAX_META,
            "CORRUPT", "Cache envelope checksum or metadata failed verification.")
    artifacts = {}
    total = 0
    folded = set()
    for suffix, result in doc["artifacts"].items():
        require(valid_suffix(suffix) and suffix.casefold() not in folded and type(result) is dict
                and result.keys() == {"sha256", "data"} and type(result["data"]) is str,
                "CORRUPT", "Malformed cache artifact.")
        folded.add(suffix.casefold())
        try:
            data = base64.b64decode(result["data"], validate=True)
        except (ValueError, binascii.Error) as exc:
            raise Fault("MR_ASSET_CACHE_CORRUPT", "Invalid encoded cache artifact.") from exc
        total += len(data)
        require(total <= MAX_DECODED and type(result["sha256"]) is str and sha(data) == result["sha256"],
                "CORRUPT", "Cache artifact checksum or byte budget failed verification.")
        artifacts[suffix] = data
    return {"artifacts": artifacts, "meta": doc["meta"]}


def secure_file(info):
    return (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid() and info.st_nlink == 1
            and stat.S_IMODE(info.st_mode) == 0o600)


def inode(info):
    return info.st_dev, info.st_ino


class Cache:
    """Use in a with block. The private cache root has no eviction or external I/O."""
    def __init__(self, root):
        path = Path(root)
        require(path.is_absolute() and ".." not in path.parts and path.name not in ("", ".", ".."),
                "PATH", "Expected an explicit absolute cache directory.")
        self._root = path
        self._fd = None
        self._manager = None

    def __enter__(self):
        require(self._fd is None, "PATH", "Cache is already open.")
        try:
            with project_root(self._root.parent) as parent:
                try:
                    os.mkdir(self._root.name, mode=0o700, dir_fd=parent)
                except FileExistsError:
                    pass
                else:
                    os.fsync(parent)
                manager = descend(parent, (self._root.name,))
                fd = manager.__enter__()
                try:
                    current = os.fstat(fd)
                    require(current.st_uid == os.geteuid() and stat.S_IMODE(current.st_mode) == 0o700,
                            "PATH", "Cache root must be privately owned mode 0700.")
                    lock = os.open(LOCK, FLAGS | os.O_CREAT, 0o600, dir_fd=fd)
                    try:
                        require(secure_file(os.fstat(lock)), "PATH", "Cache lock must be a private regular file.")
                    finally:
                        os.close(lock)
                except BaseException:
                    manager.__exit__(None, None, None)
                    raise
                self._manager, self._fd = manager, fd
                return self
        except (OSError, InventoryError) as exc:
            raise Fault("MR_ASSET_CACHE_PATH", "Cannot safely open the private cache root.") from exc

    def __exit__(self, *_):
        if self._manager is not None:
            self._manager.__exit__(None, None, None)
            self._manager, self._fd = None, None

    @contextmanager
    def _locked(self, write=False):
        fd = self._fd
        require(fd is not None, "PATH", "Open the private cache with its context manager.")
        try:
            lock = os.open(LOCK, FLAGS, dir_fd=fd)
            try:
                info = os.fstat(lock)
                require(secure_file(info), "PATH", "Cache lock must remain private.")
                fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
                require(inode(os.stat(LOCK, dir_fd=fd, follow_symlinks=False)) == inode(info), "PATH",
                        "Cache lock changed during access.")
                with project_root(self._root) as live:
                    current = os.fstat(live)
                    require(inode(current) == inode(os.fstat(fd)) and current.st_uid == os.geteuid()
                            and stat.S_IMODE(current.st_mode) == 0o700, "PATH", "Cache root changed during access.")
                yield fd
            finally:
                os.close(lock)
        except (OSError, InventoryError) as exc:
            raise Fault("MR_ASSET_CACHE_PATH", "Cannot safely access the private cache.") from exc

    @staticmethod
    def _read(fd, name):
        try:
            before = os.stat(name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        try:
            with file_fd(fd, name, before) as (handle, info):
                require(secure_file(info) and 0 < info.st_size <= MAX_ENVELOPE,
                        "CORRUPT", "Cache entry is not a private bounded file.")
                with os.fdopen(os.dup(handle), "rb") as stream:
                    data = stream.read(info.st_size + 1)
                require(len(data) == info.st_size, "CORRUPT", "Cache entry changed during reading.")
                return data
        except (OSError, InventoryError) as exc:
            raise Fault("MR_ASSET_CACHE_CORRUPT", "Cannot safely read the cache entry.") from exc

    def get(self, key):
        name = filename(key)
        with self._locked() as fd:
            raw = self._read(fd, name)
            return None if raw is None else checked(key, raw)

    def put(self, key, result):
        name = filename(key)
        data = envelope(key, result)
        with self._locked(write=True) as fd:
            raw = self._read(fd, name)
            if raw is not None:
                verified = checked(key, raw)
                require(envelope(key, verified) == data, "CONFLICT",
                        "This cache key already identifies a different verified output.")
                return False
            write_new(fd, name, data, mode=0o600)
            return True
