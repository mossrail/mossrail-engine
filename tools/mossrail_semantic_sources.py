"""Bounded, read-only snapshot of explicit local source trees for semantic tools."""
import hashlib
import json
import os
import stat

from asset_inventory import InventoryError, descend, file_fd, project_root, snapshot, valid_component
from scene_dependencies import ref_path

SCHEMA = "mossrail.semantic-sources/v1"
MAX_SELECTORS = 64
MAX_DEPTH = 12
MAX_ENTRIES = 8192
MAX_FILES = 256
MAX_SOURCE = 512 * 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_PROJECTED = 128 * 1024
MAX_PROJECTION_TOTAL = 4 * 1024 * 1024
EXTENSIONS = frozenset(".md .markdown .c .cc .cpp .cxx .h .hh .hpp .hxx .py .js .cjs .mjs .ts .tsx .rs .go .java .kt .kts .cs .gd .lua .sh".split())
SKIP_NAMES = frozenset({"build", "dist", "vendor", "third_party", "node_modules", "__pycache__", "private",
                        "credentials", "credential", "secrets", "secret", "keys", "key", "passwords",
                        "tokens", "token", "private-key", "private_key"})
SECRET_SUFFIXES = ("_secret", "-secret", "_secrets", "-secrets", "_credentials", "-credentials",
                   "_password", "-password", "_token", "-token", "_private", "-private")


class SemanticSourceError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(condition, code, message):
    if not condition:
        raise SemanticSourceError(code, message)


def declaration(path):
    if path == ".":
        return []
    try:
        parts = ref_path(path)
    except (InventoryError, UnicodeError) as error:
        raise SemanticSourceError("MR_SEMANTIC_PATH", "Use explicit safe project-relative sources.") from error
    require(len(parts) <= MAX_DEPTH, "MR_SEMANTIC_LIMIT", "Source selector exceeds directory depth.")
    require(all(not private_component(p) for p in parts), "MR_SEMANTIC_PATH", "Path is excluded from source discovery.")
    return parts


def private_component(name):
    folded = name.casefold()
    stem = folded.rsplit(".", 1)[0]
    return (not valid_component(name) or folded in SKIP_NAMES or stem in SKIP_NAMES
            or stem.endswith(SECRET_SUFFIXES) or stem.startswith(("private-", "private_", "secret-", "secret_",
                                                                 "credentials-", "credentials_")))


def supported_file(name, *, explicit=False):
    if "." not in name or private_component(name):
        return False
    suffix = "." + name.rsplit(".", 1)[-1].lower()
    return suffix in EXTENSIONS or explicit and suffix == ".json"


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",",":")).encode("ascii")


def folder_stamp(fd):
    info = os.fstat(fd)
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns


class _Scan:
    def __init__(self, root):
        self.root = root
        self.device = os.fstat(root).st_dev
        self.folders = {}
        self.sources = {}
        self.examined = self.total = 0

    def record_file(self, file, info):
        if file in self.sources:
            require(self.sources[file] == snapshot(info), "MR_SEMANTIC_CHANGED",
                    "Source changed during discovery.")
            return
        require(info.st_dev == self.device and stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
                "MR_SEMANTIC_PATH", "Only local, regular single-link source files are supported.")
        require(info.st_size <= MAX_SOURCE and self.total + info.st_size <= MAX_BYTES
                and len(self.sources) < MAX_FILES, "MR_SEMANTIC_LIMIT", "Selected sources exceed the byte or file budget.")
        self.sources[file] = snapshot(info)
        self.total += info.st_size

    def directory(self, parts, fd):
        key = tuple(parts)
        stamp = folder_stamp(fd)
        require(stamp[0] == self.device, "MR_SEMANTIC_PATH", "Cross-device source directory refused.")
        if key in self.folders:
            require(stamp == self.folders[key], "MR_SEMANTIC_CHANGED", "Directory changed during discovery.")
            return
        self.folders[key] = stamp
        names = []
        with os.scandir(fd) as stream:
            for item in stream:
                self.examined += 1
                require(self.examined <= MAX_ENTRIES, "MR_SEMANTIC_LIMIT", "Source discovery exceeds entry budget.")
                if not private_component(item.name):
                    names.append(item.name)
        for name in sorted(names):
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            child = [*parts,name]
            if len("/".join(child)) > 1024:
                continue
            if stat.S_ISDIR(info.st_mode):
                if len(child) < MAX_DEPTH:
                    with descend(fd, [name]) as sub:
                        self.directory(child, sub)
            elif (stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_dev == self.device
                  and supported_file(name)):
                self.record_file("/".join(child), info)
            # Symlinks, hardlinks, special files and non-source extensions are never consumed.
        require(folder_stamp(fd) == stamp, "MR_SEMANTIC_CHANGED", "Directory changed during discovery.")

    def select(self, parts):
        if not parts:
            self.directory([], self.root)
            return
        with descend(self.root, parts[:-1]) as parent:
            name = parts[-1]
            info = os.stat(name, dir_fd=parent, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                with descend(parent,[name]) as fd:
                    self.directory(parts, fd)
            else:
                require(supported_file(name, explicit=True), "MR_SEMANTIC_PATH", "Explicit file is not a supported source type.")
                self.record_file("/".join(parts), info)

    def read(self, file):
        parts = file.split("/")
        with descend(self.root, parts[:-1]) as parent, file_fd(parent, parts[-1]) as (fd, info):
            require(snapshot(info) == self.sources[file], "MR_SEMANTIC_CHANGED", "Source changed during discovery.")
            raw = bytearray()
            while len(raw) < info.st_size:
                chunk = os.read(fd, min(64 * 1024, info.st_size - len(raw)))
                require(chunk, "MR_SEMANTIC_CHANGED", "Source changed during read.")
                raw.extend(chunk)
        return raw

    def confirm(self):
        for parts, stamp in self.folders.items():
            with descend(self.root, list(parts)) as fd:
                require(folder_stamp(fd) == stamp, "MR_SEMANTIC_CHANGED", "Source directory changed during refresh.")
        for file, stamp in self.sources.items():
            parts = file.split("/")
            with descend(self.root, parts[:-1]) as parent, file_fd(parent, parts[-1]) as (_, info):
                require(snapshot(info) == stamp, "MR_SEMANTIC_CHANGED", "Source changed during refresh.")


def decode(raw):
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeError:
        return None
    if any(ord(ch) < 32 and ch not in "\r\n\t\f" or 127 <= ord(ch) <= 159 for ch in text):
        return None
    return text


class SourceTree:
    """Reuse pure projections by relative path and exact file bytes.

    The host supplies a *trusted* projector. Source code/Markdown is never
    imported. This class does not cache in disk or synchronize with editors.
    """
    def __init__(self, root, projector):
        require(callable(projector), "MR_SEMANTIC_ARGUMENT", "A trusted source projector is required.")
        self.root = root
        self._projector = projector
        self._records = {}
        self._selectors = set()
        self._identity = None

    def refresh(self, selectors):
        require(isinstance(selectors, (tuple,list)) and 1 <= len(selectors) <= MAX_SELECTORS
                and all(isinstance(v, str) for v in selectors) and len(set(selectors)) == len(selectors),
                "MR_SEMANTIC_ARGUMENT", "Supply 1..64 unique explicit source selectors.")
        choices = [(path, declaration(path)) for path in sorted(selectors)]
        records, files, ignored = {}, [], 0
        reused = projection_bytes = 0
        try:
            with project_root(self.root) as root:
                scan = _Scan(root)
                current_identity = folder_stamp(root)[:2]
                previous = self._records if current_identity == self._identity else {}
                for path, parts in choices:
                    try:
                        scan.select(parts)
                    except FileNotFoundError as err:
                        # A selector from the last successful refresh may have
                        # been deleted. A first-time typo is not an empty tree.
                        if current_identity != self._identity or path not in self._selectors:
                            raise SemanticSourceError("MR_SEMANTIC_SOURCE", "Selected source does not exist.") from err
                for path in sorted(scan.sources):
                    raw = scan.read(path)
                    revision = hashlib.sha256(raw).hexdigest()
                    old = previous.get(path)
                    if old and old[0] == revision:
                        projection = old[1]
                        reused += 1
                    else:
                        text = decode(raw)
                        if text is None:
                            require(path not in selectors, "MR_SEMANTIC_FORMAT", "Explicit source is not UTF-8 text.")
                            ignored += 1
                            continue
                        try:
                            projection = canonical(self._projector(path, text))
                        except (ValueError, TypeError, UnicodeError, RecursionError) as err:
                            raise SemanticSourceError("MR_SEMANTIC_PROJECTION", "Projector did not return bounded JSON.") from err
                    projection_bytes += len(projection)
                    require(len(projection) <= MAX_PROJECTED and projection_bytes <= MAX_PROJECTION_TOTAL,
                            "MR_SEMANTIC_LIMIT", "Source projections exceed the byte budget.")
                    records[path] = (revision, projection)
                    files.append({"path":path,"sha256":revision,"bytes":len(raw),"projection":json.loads(projection)})
                scan.confirm()
        except InventoryError as err:
            raise SemanticSourceError("MR_SEMANTIC_SOURCE", "Workspace/source is missing, unsafe or changed.") from err
        except OSError as err:
            raise SemanticSourceError("MR_SEMANTIC_SOURCE", "Workspace/source could not be read safely.") from err
        changed = sorted(path for path in records if path not in previous or previous[path][0] != records[path][0])
        removed = sorted(set(self._records)-set(records))
        digest = hashlib.sha256(canonical([[row["path"],row["sha256"]] for row in files])).hexdigest()
        self._identity, self._records, self._selectors = current_identity, records, set(selectors)
        return {"schema":SCHEMA,"revision":digest,"files":files,"changed":changed,"removed":removed,
                "reused":reused,"nontext_ignored":ignored}
