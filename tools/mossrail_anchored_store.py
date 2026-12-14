"""Lazily load byte-pinned source fragments for an additive local world."""
from copy import deepcopy
from decimal import Decimal
import hashlib
import os
from pathlib import Path
import re
from threading import RLock

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_document import Fault, decode, fail
from scene_dependencies import ref_path

ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
DECIMAL = re.compile(r"[+-]?(?:0|[1-9][0-9]{0,16})(?:\.[0-9]{1,6})?\Z")
MAX_COORD = 10**16
MAX_INSTANCES = 128
MAX_ACTIVE = 32
MAX_MANIFEST = 256 * 1024
MAX_FRAGMENT = 1024 * 1024
MAX_BYTES = 8 * 1024 * 1024
MAX_INSTANCED_BYTES = 16 * 1024 * 1024


def require(ok, code, message):
    if not ok:
        fail("MR_ANCHORED_WORLD_" + code, message)


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def valid_origin(value):
    def axis(x):
        return (type(x) is int and abs(x) <= MAX_COORD or type(x) is str
                and DECIMAL.fullmatch(x) is not None and Decimal(x).copy_abs() <= MAX_COORD)
    return type(value) is list and len(value) == 3 and all(axis(x) for x in value)


def checksum(raw):
    return hashlib.sha256(raw).hexdigest()


def plain(root, parts, cap):
    try:
        with descend(root, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (source, info):
            require(0 < info.st_size <= cap, "LIMIT", "World JSON file is empty or too large.")
            with os.fdopen(os.dup(source), "rb") as stream:
                raw = stream.read(info.st_size + 1)
            require(len(raw) == info.st_size, "PATH", "World JSON changed while being read.")
            return raw
    except (OSError, InventoryError) as exc:
        raise Fault("MR_ANCHORED_WORLD_PATH", "Cannot securely read the selected world JSON file.") from exc


def document(raw):
    try:
        value = decode(raw)
    except Fault as exc:
        raise Fault("MR_ANCHORED_WORLD_SCHEMA", "Expected a valid world JSON document.") from exc
    require(type(value) is dict and type(value.get("version")) is int and value["version"] == 1,
            "SCHEMA", "Expected a version-one world document.")
    return value


def bounded_data(value, nesting=0, budget=None):
    if budget is None:
        budget = [16384]
    budget[0] -= 1
    require(nesting <= 24 and budget[0] >= 0, "LIMIT", "Global data exceeds its nesting or element budget.")
    if type(value) is dict:
        for item in value.values():
            bounded_data(item, nesting + 1, budget)
    elif type(value) is list:
        for item in value:
            bounded_data(item, nesting + 1, budget)


def directory_identity(fd):
    info = os.fstat(fd)
    return info.st_dev, info.st_ino


class WorldStore:
    """Retain active snapshots only and reuse instances sharing a source pin."""
    def __init__(self, manifest_path):
        path = Path(manifest_path)
        self._parent = path.parent.absolute()
        try:
            with project_root(self._parent) as folder:
                self._identity = directory_identity(folder)
                raw = plain(folder, (path.name,), MAX_MANIFEST)
        except InventoryError as exc:
            raise Fault("MR_ANCHORED_WORLD_PATH", "Cannot securely open the world directory.") from exc
        self.manifest_sha256 = checksum(raw)
        value = document(raw)
        require(value.keys() == {"version", "instances", "global"}
                and type(value["instances"]) is list and 1 <= len(value["instances"]) <= MAX_INSTANCES
                and type(value["global"]) is dict, "SCHEMA", "Expected an exact anchored world manifest.")
        bounded_data(value["global"])
        self._global = value["global"]
        self._instances = {}
        paths = {}
        for entry in value["instances"]:
            require(type(entry) is dict and entry.keys() == {"id", "path", "sha256", "origin"}
                    and identifier(entry["id"]) and entry["id"] not in self._instances
                    and type(entry["path"]) is str and type(entry["sha256"]) is str
                    and SHA.fullmatch(entry["sha256"]) and valid_origin(entry["origin"]),
                    "SCHEMA", "Malformed or duplicate anchored world instance.")
            try:
                parts = tuple(ref_path(entry["path"]))
            except InventoryError as exc:
                raise Fault("MR_ANCHORED_WORLD_PATH", "Invalid or private world fragment path.") from exc
            require(parts[-1].endswith(".json"), "PATH", "World fragments must reference relative JSON files.")
            key = parts, entry["sha256"]
            folded = entry["path"].casefold()
            require(folded not in paths or paths[folded] == key, "PATH",
                    "One fragment path must use one exact spelling and checksum.")
            paths[folded] = key
            self._instances[entry["id"]] = (key, entry["origin"])
        self._active = set()
        self._cache = {}
        self._generation = 0
        self._lock = RLock()

    @property
    def global_state(self):
        return deepcopy(self._global)

    def set_active(self, ids):
        require(type(ids) in (tuple, list) and len(ids) <= MAX_ACTIVE
                and all(identifier(name) and name in self._instances for name in ids)
                and len(ids) == len(set(ids)), "SCHEMA",
                "Expected distinct registered instance IDs inside the active bound.")
        with self._lock:
            selected = set(ids)
            keys = {self._instances[name][0] for name in selected}
            cache = {key: value for key, value in self._cache.items() if key in keys}
            new = sorted(keys - cache.keys())
            total = sum(size for size, _ in cache.values())
            if new:
                try:
                    with project_root(self._parent) as folder:
                        require(directory_identity(folder) == self._identity, "PATH",
                                "World directory changed before loading.")
                        for key in new:
                            path, pin = key
                            raw = plain(folder, path, min(MAX_FRAGMENT, MAX_BYTES - total))
                            require(checksum(raw) == pin, "PIN", "Selected world fragment failed its exact SHA-256 pin.")
                            fragment = document(raw)
                            require(fragment.keys() == {"version", "nodes", "boxes", "volumes"}
                                    and all(type(fragment[field]) is list and len(fragment[field]) <= 512
                                            and all(type(row) is dict for row in fragment[field])
                                            for field in ("nodes", "boxes", "volumes")),
                                    "SCHEMA", "Expected bounded node, box and volume arrays in a world fragment.")
                            # Full geometry and graph validation belongs to assembly.
                            cache[key] = len(raw), fragment
                            total += len(raw)
                        with project_root(self._parent) as live:
                            require(directory_identity(live) == self._identity, "PATH",
                                    "World directory moved during loading.")
                except InventoryError as exc:
                    raise Fault("MR_ANCHORED_WORLD_PATH", "Cannot securely re-open the world directory.") from exc
            require(sum(cache[self._instances[name][0]][0] for name in selected) <= MAX_INSTANCED_BYTES,
                    "LIMIT", "Active instance composition exceeds the expanded byte budget.")
            loaded = sorted(selected - self._active)
            unloaded = sorted(self._active - selected)
            reused = sorted(self._active & selected)
            if loaded or unloaded:
                self._generation += 1
            self._active, self._cache = selected, cache
            return {"active": sorted(selected), "loaded": loaded, "unloaded": unloaded, "reused": reused,
                    "files_opened": len(new), "active_bytes": total, "generation": self._generation}

    def documents(self):
        with self._lock:
            result = []
            for name in sorted(self._active):
                key, origin = self._instances[name]
                result.append({"instance": name, "origin": list(origin), "fragment": deepcopy(self._cache[key][1])})
            return result
