"""Offline metadata migration and integrity locks for Mossrail game projects."""
import hashlib
import json
import os
from pathlib import PurePosixPath
import re
import secrets
import stat
import tomllib

from asset_inventory import (
    InventoryError, PRIVATE_NAMES, PRIVATE_SUFFIXES, descend, file_fd, project_root, relparts,
)
from scene_dependencies import strict_json

SCHEMA = "mossrail.project/v1"
LOCK_SCHEMA = "mossrail.project-lock/v1"
MANIFEST = "mossrail.toml"
LOCK = "mossrail.lock"
LAYOUT = (
    "design", "assets", "scenes", "prefabs", "scripts", "components", "systems",
    "gameplay", "ui", "levels", "worlds", "dialogues", "quests", "localization",
    "data", "settings", "tests", "tools",
)
ASSET_LAYOUT = (
    "sprites", "textures", "models", "materials", "shaders", "animations", "audio",
    "fonts", "cinematics",
)
FOLDERS = (*LAYOUT, "builds", *("assets/" + name for name in ASSET_LAYOUT))
LEGACY = ("music", "sfx", "sprites")
ROOT_DOCS = ("AGENTS.md", "README.md", "input.json")
DESIGN_DOCS = {
    "AGENTS.md": "# Trabalho neste projeto\n\nLeia a direção e os requisitos em design/. Revise as mudanças e rode os testes antes de selar o projeto. Novas imagens devem vir do gerador de imagens.\n",
    "README.md": "# Projeto Mossrail\n\nA entrada do jogo está em mossrail.toml. Verifique os fontes com `mossrail project check` e consulte design/ antes de editar.\n",
    "design/game_design.md": "# Design do jogo\n\nDocumente o objetivo do jogador, as regras, a progressão e os critérios de teste.\n",
    "design/art_direction.md": "# Direção de arte\n\nRegistre referências, paleta, escala, procedência e critérios de legibilidade. Não desenhe novos assets por código.\n",
    "design/technical_design.md": "# Projeto técnico\n\nAnote a entrada de runtime, sistemas, plataformas alvo, dependências e orçamentos.\n",
    "design/narrative.md": "# Narrativa\n\nRegistre premissa, personagens, estrutura e textos que precisam de localização.\n",
    "design/requirements.json": '{"version":1,"requirements":[]}\n',
}
REQUIRED_DOCS = frozenset(DESIGN_DOCS)

MAX_FILES = 4096
MAX_ENTRIES = 8192
MAX_FILE = 64 * 1024**2
MAX_TOTAL = 256 * 1024**2
MAX_LOCK = 4 * 1024**2
PROJECT_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
MODE_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


class ProjectError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(accepted, code, message):
    if not accepted:
        raise ProjectError(code, message)


def allowed_path(path):
    pieces = relparts(path)
    require(all(p.casefold() not in PRIVATE_NAMES and PurePosixPath(p).suffix.lower()
                not in PRIVATE_SUFFIXES for p in pieces), "MR_PROJECT_PATH",
            "Private files cannot be declared as project sources.")
    return pieces


def read_bytes(root, name, maximum):
    with file_fd(root, name) as (fd, st):
        require(st.st_size <= maximum, "MR_PROJECT_LIMIT", "Metadata file exceeds its byte budget.")
        with os.fdopen(os.dup(fd), "rb") as source:
            return source.read(maximum + 1)


def present(root, name):
    try:
        os.stat(name, dir_fd=root, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def manifest(raw):
    try:
        info = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError, OverflowError) as exc:
        raise ProjectError("MR_PROJECT_MANIFEST", "Invalid UTF-8 TOML manifest.") from exc
    require(set(info) == {"schema", "id", "entry", "legacy_roots"}
            and info["schema"] == SCHEMA
            and isinstance(info["id"], str) and PROJECT_ID.fullmatch(info["id"])
            and isinstance(info["legacy_roots"], list)
            and all(isinstance(x, str) and x in LEGACY for x in info["legacy_roots"])
            and len(set(info["legacy_roots"])) == len(info["legacy_roots"]),
            "MR_PROJECT_MANIFEST", "Manifest v1 requires schema, id, entry, and unique known legacy roots.")
    parts = allowed_path(info["entry"])
    require((parts == ["project.json"] or parts == ["project.toml"] or
             (len(parts) > 1 and parts[0] in ("scenes", "settings", "data")))
            and parts[-1].endswith((".json", ".toml")), "MR_PROJECT_ENTRY",
            "Entry must be project.json, project.toml, or a JSON/TOML source in scenes, settings or data.")
    return info


def stat_stamp(st):
    return st.st_dev, st.st_ino, st.st_mtime_ns, st.st_ctime_ns


def lock_payload(root, raw_manifest):
    declarations = manifest(raw_manifest)
    result = {MANIFEST: [len(raw_manifest), hashlib.sha256(raw_manifest).hexdigest()]}
    total, examined = len(raw_manifest), 0
    dev = os.fstat(root).st_dev
    for folder in FOLDERS:
        try:
            with descend(root, folder.split("/")) as fd:
                require(os.fstat(fd).st_dev == dev, "MR_PROJECT_LAYOUT", "Cross-device layout path: " + folder)
        except OSError as exc:
            raise ProjectError("MR_PROJECT_LAYOUT", "Missing or unsafe layout path: " + folder) from exc

    def capture(fd, name, path):
        nonlocal total
        with file_fd(fd, name) as (source, st):
            require(st.st_dev == dev, "MR_PROJECT_PATH", "Cross-device source: " + path)
            require(st.st_size <= MAX_FILE and total + st.st_size <= MAX_TOTAL and
                    len(result) < MAX_FILES, "MR_PROJECT_LIMIT", "Project sources exceed lock budget.")
            checksum, remaining = hashlib.sha256(), st.st_size
            while remaining:
                block = os.read(source, min(remaining, 256 * 1024))
                require(bool(block), "MR_PROJECT_CHANGED", "Source changed while reading: " + path)
                checksum.update(block)
                remaining -= len(block)
            result[path] = [st.st_size, checksum.hexdigest()]
            total += st.st_size

    def walk(parent, name, path, depth):
        nonlocal examined
        require(depth < 20, "MR_PROJECT_LIMIT", "Project exceeds the directory depth budget.")
        with directory(parent, name) as child:
            before = stat_stamp(os.fstat(child))
            require(before[0] == dev, "MR_PROJECT_PATH", "Cross-device directory: " + path)
            seen = set()
            with os.scandir(child) as entries:
                for entry in entries:
                    examined += 1
                    require(examined <= MAX_ENTRIES, "MR_PROJECT_LIMIT", "Too many project entries.")
                    p = path + "/" + entry.name
                    if (entry.name.startswith(".") or entry.name.casefold() in PRIVATE_NAMES or
                            PurePosixPath(entry.name).suffix.lower() in PRIVATE_SUFFIXES):
                        continue
                    allowed_path(p)
                    folded = entry.name.casefold()
                    require(folded not in seen, "MR_PROJECT_PATH", "Case-insensitive path collision: " + p)
                    seen.add(folded)
                    if entry.is_dir(follow_symlinks=False):
                        walk(child, entry.name, p, depth + 1)
                    else:
                        capture(child, entry.name, p)
            require(stat_stamp(os.stat(name, dir_fd=parent, follow_symlinks=False)) == before,
                    "MR_PROJECT_CHANGED", "Directory changed while reading: " + path)

    before = stat_stamp(os.fstat(root))
    for name in (*LAYOUT, *declarations["legacy_roots"]):
        walk(root, name, name, 0)
    for name in {*ROOT_DOCS, declarations["entry"]}:
        if "/" not in name and present(root, name):
            capture(root, name, name)
    require(declarations["entry"] in result, "MR_PROJECT_ENTRY", "Project entry file is missing.")
    require(read_bytes(root, MANIFEST, 16 * 1024) == raw_manifest and
            stat_stamp(os.fstat(root)) == before, "MR_PROJECT_CHANGED", "Project changed during scan.")
    return {"schema": LOCK_SCHEMA, "project_id": declarations["id"],
            "entry": declarations["entry"], "files": [
                {"path": path, "bytes": result[path][0], "sha256": result[path][1]}
                for path in sorted(result)
            ]}


class directory:
    def __init__(self, fd, name):
        self.parent, self.name = fd, name

    def __enter__(self):
        self.fd = os.open(self.name, MODE_DIRECTORY, dir_fd=self.parent)
        return self.fd

    def __exit__(self, *_):
        os.close(self.fd)


def exclusive(root, name, raw):
    fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=root)
    try:
        with os.fdopen(fd, "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
    except BaseException:
        os.unlink(name, dir_fd=root)
        raise


def write_atomic(root, name, raw):
    temporary = ".mossrail-project-" + secrets.token_hex(16)
    exclusive(root, temporary, raw)
    try:
        os.replace(temporary, name, src_dir_fd=root, dst_dir_fd=root)
        os.fsync(root)
    finally:
        if present(root, temporary):
            os.unlink(temporary, dir_fd=root)


def show(lock):
    result = {key: lock[key] for key in ("schema", "project_id", "entry")}
    result["files"] = len(lock["files"])
    return result


def encoded(data):
    return (json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")


def check(root, data):
    try:
        stored = strict_json(read_bytes(root, LOCK, MAX_LOCK))
        # Also reject overflowed floats, NaNs and unpaired surrogates.
        encoded(stored)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise ProjectError("MR_PROJECT_LOCK", "Invalid UTF-8 JSON lock.") from exc
    require(isinstance(stored, dict) and set(stored) == set(data) and
            stored.get("schema") == LOCK_SCHEMA and isinstance(stored.get("files"), list)
            and len(stored["files"]) <= MAX_FILES,
            "MR_PROJECT_LOCK", "Invalid lock format; inspect and explicitly reseal.")
    previous = {}
    for row in stored["files"]:
        require(isinstance(row, dict) and set(row) == {"path", "bytes", "sha256"} and
                isinstance(row["path"], str) and type(row["bytes"]) is int and row["bytes"] >= 0
                and isinstance(row["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                and row["path"] not in previous,
                "MR_PROJECT_LOCK", "Invalid or duplicate lock row.")
        allowed_path(row["path"])
        previous[row["path"]] = row
    current = {row["path"]: row for row in data["files"]}
    groups = {
        "added": sorted(current.keys() - previous.keys()),
        "removed": sorted(previous.keys() - current.keys()),
        "changed": sorted(path for path in current.keys() & previous.keys() if current[path] != previous[path]),
    }
    matches = encoded(stored) == encoded(data)
    return {**show(data), "ok": matches, "status": "verified" if matches else "drift",
            "differences": {key: value[:24] for key, value in groups.items()},
            "difference_counts": {key: len(value) for key, value in groups.items()}}


def manifest_data(project_id, entry, legacy):
    require(isinstance(project_id, str) and PROJECT_ID.fullmatch(project_id), "MR_PROJECT_ID",
            "Project id must be a lowercase identifier (1–64 characters).")
    raw = (f'schema = "{SCHEMA}"\nid = "{project_id}"\nentry = {json.dumps(entry, ensure_ascii=False)}\n'
           f'legacy_roots = {json.dumps(legacy)}\n').encode("utf-8")
    manifest(raw)
    return raw


class WriteSet:
    """Rollback files and empty directories created by this local operation."""
    def __init__(self, root):
        self.root = root
        self.files = []
        self.folders = []

    def folder(self, path):
        *parts, name = path.split("/")
        with descend(self.root, parts) as parent:
            try:
                os.mkdir(name, 0o755, dir_fd=parent)
                self.folders.append(path)
            except FileExistsError:
                with directory(parent, name):
                    pass

    def write(self, path, data):
        *parts, name = path.split("/")
        with descend(self.root, parts) as parent:
            exclusive(parent, name, data)
            self.files.append(path)

    def seed_docs(self):
        for path, contents in DESIGN_DOCS.items():
            *parts, name = path.split("/")
            with descend(self.root, parts) as parent:
                if present(parent, name):
                    with file_fd(parent, name):
                        pass
                    continue
            self.write(path, contents.encode("utf-8"))

    def lock(self, raw):
        self.write(MANIFEST, raw)
        data = lock_payload(self.root, raw)
        lock_raw = encoded(data)
        require(len(lock_raw) <= MAX_LOCK, "MR_PROJECT_LIMIT", "Lock exceeds its byte budget.")
        self.write(LOCK, lock_raw)
        os.fsync(self.root)
        return data

    def __enter__(self):
        return self

    def __exit__(self, exc, *_):
        if exc is None:
            return
        for path in reversed(self.files):
            *parts, name = path.split("/")
            with descend(self.root, parts) as parent:
                os.unlink(name, dir_fd=parent)
        for path in reversed(self.folders):
            *parts, name = path.split("/")
            with descend(self.root, parts) as parent:
                try:
                    os.rmdir(name, dir_fd=parent)
                except OSError:
                    pass  # Never remove content another process has added.


def migrate(root, project_id, entry):
    require(not present(root, MANIFEST) and not present(root, LOCK), "MR_PROJECT_EXISTS",
            "Manifest or lock already exists; use check/seal.")
    legacy = [name for name in LEGACY if present(root, name)]
    raw = manifest_data(project_id, entry, legacy)

    # Validate known paths before creating anything. Existing sources are never moved or edited.
    for name in (*LAYOUT, "builds", *legacy):
        if present(root, name):
            with directory(root, name):
                pass
    parts = allowed_path(entry)
    with descend(root, parts[:-1]) as parent:
        with file_fd(parent, parts[-1]):
            pass
    with WriteSet(root) as changes:
        for folder in FOLDERS:
            changes.folder(folder)
        changes.seed_docs()
        data = changes.lock(raw)
        return {**show(data), "ok": True, "status": "migrated",
                "directories_created": len(changes.folders)}


def copy_source(source, target, row):
    """Copy only regular bytes explicitly attested by the source lock."""
    path = row["path"]
    *parts, name = allowed_path(path)
    for i in range(1, len(parts) + 1):
        target.folder("/".join(parts[:i]))
    with descend(source, parts) as parent:
        data = read_bytes(parent, name, MAX_FILE)
    require(len(data) == row["bytes"] and hashlib.sha256(data).hexdigest() == row["sha256"],
            "MR_PROJECT_CHANGED", "Source bytes do not match the verified lock: " + path)
    target.write(path, data)


def initialize(root, source_path, project_id):
    # Use an explicitly chosen, empty root: no implicit writes alongside the seed.
    with os.scandir(root) as listing:
        require(next(listing, None) is None, "MR_PROJECT_DESTINATION",
                "New project destination must be an existing empty directory.")
    with project_root(source_path) as source:
        source_raw = read_bytes(source, MANIFEST, 16 * 1024)
        source_manifest = manifest(source_raw)
        seed = lock_payload(source, source_raw)
        require(check(source, seed)["ok"], "MR_PROJECT_SEED_DRIFT",
                "Seed project no longer matches its lock. Review it before making a new project.")
        raw = manifest_data(project_id, source_manifest["entry"], source_manifest["legacy_roots"])
        with WriteSet(root) as changes:
            for folder in (*FOLDERS, *source_manifest["legacy_roots"]):
                changes.folder(folder)
            for row in seed["files"]:
                if row["path"] != MANIFEST:
                    copy_source(source, changes, row)
            changes.seed_docs()
            data = changes.lock(raw)
            return {**show(data), "ok": True, "status": "initialized",
                    "seed_project_id": source_manifest["id"], "directories_created": len(changes.folders)}


def strict_layout(data):
    missing = sorted(REQUIRED_DOCS - {row["path"] for row in data["files"]})
    require(not missing, "MR_PROJECT_LAYOUT", "Missing document paths: " + ", ".join(missing))


def run(path, action, *, project_id=None, entry=None, source=None, strict=False):
    try:
        with project_root(path) as root:
            if action == "migrate":
                return migrate(root, project_id, entry)
            if action == "init":
                return initialize(root, source, project_id)
            raw = read_bytes(root, MANIFEST, 16 * 1024)
            data = lock_payload(root, raw)
            if action == "check":
                if strict:
                    strict_layout(data)
                return check(root, data)
            if action == "seal":
                # Existing non-regular lock must never be replaced.
                if present(root, LOCK):
                    with file_fd(root, LOCK):
                        pass
                lock_raw = encoded(data)
                require(len(lock_raw) <= MAX_LOCK, "MR_PROJECT_LIMIT", "Lock exceeds its byte budget.")
                write_atomic(root, LOCK, lock_raw)
                return {**show(data), "ok": True, "status": "sealed"}
            raise ProjectError("MR_PROJECT_ARGUMENT", "Unknown project action.")
    except InventoryError as exc:
        raise ProjectError("MR_PROJECT_SOURCE", str(exc)) from exc
    except OSError as exc:
        raise ProjectError("MR_PROJECT_IO", "Cannot read/write project metadata or a required real directory.") from exc
