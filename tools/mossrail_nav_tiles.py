"""Lazy and atomic reads of byte-pinned tiles for the offline navigation world."""
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
from threading import RLock

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_document import Fault, decode, fail
from scene_dependencies import ref_path

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
HASH = re.compile(r"[0-9a-f]{64}\Z")
MODES = {"walk", "water", "air", "vehicle"}
MAX_TILES = 128
MAX_ACTIVE = 32
MAX_LINKS = 256
MAX_TILE_BYTES = 1024 * 1024
MAX_MANIFEST_BYTES = 256 * 1024
MAX_ACTIVE_BYTES = 8 * 1024 * 1024


def require(ok, kind, message):
    if not ok:
        fail("MR_NAV_TILE_" + kind, message)


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def identity(fd):
    current = os.fstat(fd)
    return current.st_dev, current.st_ino


def snapshot(root, parts, cap):
    try:
        with descend(root, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (fd, info):
            require(0 < info.st_size <= cap, "LIMIT", "Navigation file exceeds the allowed byte budget or is empty.")
            with os.fdopen(os.dup(fd), "rb") as stream:
                result = stream.read(info.st_size + 1)
            require(len(result) == info.st_size, "PATH", "Navigation file changed during reading.")
            return result
    except (OSError, InventoryError) as exc:
        raise Fault("MR_NAV_TILE_PATH", "Cannot safely read the selected navigation file.") from exc


def document(raw):
    try:
        data = decode(raw)
    except Fault as exc:
        raise Fault("MR_NAV_TILE_SCHEMA", "Navigation file is not bounded valid JSON.") from exc
    require(type(data) is dict and type(data.get("version")) is int and data["version"] == 1,
            "SCHEMA", "Expected a version-one navigation document.")
    return data


def descriptors(data):
    require(data.keys() == {"version", "tiles", "links"}
            and type(data["tiles"]) is list and 1 <= len(data["tiles"]) <= MAX_TILES
            and type(data["links"]) is list and len(data["links"]) <= MAX_LINKS,
            "SCHEMA", "Expected a bounded navigation manifest with tiles and links.")
    tiles, paths = {}, set()
    for tile in data["tiles"]:
        require(type(tile) is dict and tile.keys() == {"id", "path", "sha256"}
                and identifier(tile["id"]) and tile["id"] not in tiles
                and type(tile["path"]) is str
                and type(tile["sha256"]) is str and HASH.fullmatch(tile["sha256"]),
                "SCHEMA", "Expected unique navigation tile IDs, relative paths and exact SHA-256.")
        try:
            parts = ref_path(tile["path"])
        except InventoryError as exc:
            raise Fault("MR_NAV_TILE_PATH", "Invalid navigation tile path.") from exc
        folded = tile["path"].casefold()
        require(folded not in paths and parts[-1].endswith(".json"), "PATH",
                "Expected unique JSON tile file paths.")
        paths.add(folded)
        tiles[tile["id"]] = (parts, tile["sha256"])
    links, link_ids = [], set()
    for link in data["links"]:
        require(type(link) is dict and link.keys() == {"id", "src", "dst", "modes", "cost", "bidirectional"}
                and identifier(link["id"]) and link["id"] not in link_ids
                and type(link["cost"]) is int and 1 <= link["cost"] <= 1_000_000_000
                and type(link["bidirectional"]) is bool,
                "SCHEMA", "Malformed or duplicate off-mesh navigation link.")
        for key in ("src", "dst"):
            value = link[key]
            require(type(value) is str and value.count(".") == 1
                    and all(identifier(part) for part in value.split("."))
                    and value.split(".")[0] in tiles,
                    "SCHEMA", "Off-mesh link references an invalid or unknown tile prefix.")
        modes = link["modes"]
        require(link["src"] != link["dst"] and type(modes) is list and 1 <= len(modes) <= len(MODES)
                and all(type(mode) is str and mode in MODES for mode in modes)
                and len(modes) == len(set(modes)),
                "SCHEMA", "Off-mesh link requires distinct endpoints and valid traversal modes.")
        link_ids.add(link["id"])
        links.append({**link, "modes": sorted(modes)})
    return tiles, sorted(links, key=lambda item: item["id"])


class TileStore:
    """Pinned manifest and retained active snapshot, without inactive file I/O."""
    def __init__(self, manifest_path):
        manifest = Path(manifest_path)
        self._parent = manifest.parent.absolute()
        try:
            with project_root(self._parent) as root:
                self._identity = identity(root)
                raw = snapshot(root, (manifest.name,), MAX_MANIFEST_BYTES)
        except InventoryError as exc:
            raise Fault("MR_NAV_TILE_PATH", "Cannot safely open the manifest directory.") from exc
        self._tiles, self._links = descriptors(document(raw))
        self._active = {}
        self._generation = 0
        self._lock = RLock()

    def set_active(self, tile_ids):
        require(type(tile_ids) in (list, tuple) and len(tile_ids) <= MAX_ACTIVE
                and all(identifier(name) and name in self._tiles for name in tile_ids)
                and len(tile_ids) == len(set(tile_ids)),
                "SCHEMA", "Expected distinct registered IDs inside the active tile budget.")
        with self._lock:
            active = set(tile_ids)
            prior = self._active.keys()
            loaded = sorted(active - prior)
            unloaded = sorted(prior - active)
            reused = sorted(prior & active)
            selected = {name: self._active[name] for name in reused}
            total = sum(size for size, _ in selected.values())
            if loaded:
                try:
                    with project_root(self._parent) as root:
                        require(identity(root) == self._identity, "PATH", "Navigation root changed during activation.")
                        for name in loaded:
                            path, expected = self._tiles[name]
                            raw = snapshot(root, path, min(MAX_TILE_BYTES, MAX_ACTIVE_BYTES - total))
                            require(hashlib.sha256(raw).hexdigest() == expected, "PIN",
                                    "A selected navigation tile does not match its exact SHA-256 pin.")
                            tile = document(raw)
                            require(tile.keys() == {"version", "id", "regions"} and tile["id"] == name
                                    and type(tile["regions"]) is list and len(tile["regions"]) <= 256,
                                    "SCHEMA", "Selected tile has the wrong ID or malformed region table.")
                            selected[name] = len(raw), tile
                            total += len(raw)
                        with project_root(self._parent) as retained:
                            require(identity(retained) == self._identity, "PATH",
                                    "Navigation root moved during activation.")
                except InventoryError as exc:
                    raise Fault("MR_NAV_TILE_PATH", "Cannot safely re-open the navigation root.") from exc
            if loaded or unloaded:
                self._generation += 1
            self._active = selected
            return {"active": sorted(active), "loaded": loaded, "unloaded": unloaded, "reused": reused,
                    "generation": self._generation, "active_bytes": total}

    def documents(self):
        with self._lock:
            return [deepcopy(self._active[name][1]) for name in sorted(self._active)]

    def links(self):
        return deepcopy(self._links)
