"""Copy a bounded portable project seed, then stage only two authored edits."""
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat

from asset_inventory import InventoryError, descend, project_root
from mossrail_document import Fault, address, decode, encode

SCHEMA = "MR_CYCLE_SCHEMA"
STAGE = "MR_CYCLE_STAGE"
MAX_FILES = 128
MAX_BYTES = 16 * 1024 * 1024
MAX_PROJECT_BYTES = 8 * 1024 * 1024
MAX_INPUT_BYTES = 1024 * 1024
ALLOWED = {"sprites": {".json", ".png", ".txt", ".ascii"},
           "music": {".mml"}, "sfx": {".json"}}
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
ACTOR = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
PRIVATE = {"credentials.json", "secrets.json"}


def require(condition, code, message):
    if not condition:
        raise Fault(code, message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def point(value):
    return (type(value) is list and len(value) == 2 and
            all(type(coord) is int and 0 <= coord <= 65535 for coord in value))


def valid_dialogue(value):
    if type(value) is not str or not value.strip():
        return False
    try:
        return len(value.encode("utf-8")) <= 1024 and all(c.isprintable() or c == "\n" for c in value)
    except UnicodeError:
        return False


def source_files(workspace, source):
    # Enumerate only the three known dependency directories. Unknown files at
    # the project root are outside scope and never copied or read.
    definitions = {"project.json": MAX_PROJECT_BYTES, "input.json": MAX_INPUT_BYTES}
    try:
        with descend(workspace.root, address(source)) as seed:
            for folder, extensions in ALLOWED.items():
                try:
                    os.stat(folder, dir_fd=seed, follow_symlinks=False)
                except FileNotFoundError:
                    continue
                with descend(seed, [folder]) as assets:
                    names = set()
                    with os.scandir(assets) as entries:
                        for item in entries:
                            name = item.name
                            folded = name.casefold()
                            require(len(definitions) < MAX_FILES, STAGE, "Cycle seed file limit exceeded.")
                            require(NAME.fullmatch(name) is not None and Path(name).suffix in extensions
                                    and folded not in PRIVATE and folded not in names, STAGE,
                                    "Cycle seed contains an unsupported dependency file.")
                            info = item.stat(follow_symlinks=False)
                            require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, STAGE,
                                    "Cycle seed dependencies must be regular, unaliased files.")
                            names.add(folded)
                            definitions[f"{folder}/{name}"] = MAX_BYTES
        data, total = {}, 0
        for path, limit in sorted(definitions.items()):
            raw, _ = workspace.read(f"{source}/{path}", min(limit, MAX_BYTES - total))
            total += len(raw)
            data[path] = raw
        return data
    except (OSError, InventoryError) as exc:
        raise Fault(STAGE, "Could not read a safe cycle seed and its declared dependency directories.") from exc


def stage(workspace, recipe, root):
    """Materialize clean before/after directories under a caller-owned stage."""
    require(type(recipe) is dict and {"source", "before_goal", "after_goal", "dialogue"} <= recipe.keys(),
            SCHEMA, "Missing cycle staging recipe fields.")
    source, before_goal, after_goal, dialogue = (recipe[k] for k in
                                                 ("source", "before_goal", "after_goal", "dialogue"))
    address(source)
    require(point(before_goal) and point(after_goal) and before_goal != after_goal,
            SCHEMA, "Expected two distinct integer goal positions.")
    require(type(dialogue) is dict and dialogue.keys() == {"actor", "text"}
            and type(dialogue["actor"]) is str and ACTOR.fullmatch(dialogue["actor"]) is not None
            and valid_dialogue(dialogue["text"]), SCHEMA, "Expected a named actor and bounded dialogue text.")
    actor, message = dialogue["actor"], dialogue["text"]

    data = source_files(workspace, source)
    project = decode(data["project.json"])
    require(type(project) is dict and type(project.get("actors")) is list, STAGE,
            "Expected a portable project with named actors.")
    require(all(type(item) is dict for item in project["actors"]), STAGE,
            "Malformed cycle seed actors.")
    matched = [i for i, item in enumerate(project["actors"]) if item.get("id") == actor]
    require(len(matched) == 1, STAGE, "Dialogue must target exactly one actor in the project seed.")
    target = matched[0]
    before = deepcopy(project)
    after = deepcopy(project)
    before["goal"] = before_goal
    after["goal"] = after_goal
    after["actors"][target]["dialogue"] = message
    variants = {"before": encode(before), "after": encode(after)}

    root = Path(root).absolute()
    source_path = workspace.path / source
    require(not root.is_relative_to(source_path), STAGE, "Cycle output cannot be staged inside its seed.")
    created = []
    try:
        with project_root(root) as destination:
            require(not any(os.path.lexists(root / name) for name in variants), STAGE,
                    "Cycle staging directories already exist.")
            for name, manifest in variants.items():
                os.mkdir(name, 0o700, dir_fd=destination)
                folder = root / name
                created.append(folder)
                for path, raw in data.items():
                    output = folder / path
                    output.parent.mkdir(mode=0o700, exist_ok=True)
                    with output.open("xb") as stream:
                        stream.write(manifest if path == "project.json" else raw)
    except (OSError, InventoryError) as exc:
        for folder in reversed(created):
            shutil.rmtree(folder)
        raise Fault(STAGE, "Could not stage the portable cycle project.") from exc

    inventory = [{"path": path, "sha256": digest(raw), "bytes": len(raw)} for path, raw in data.items()]
    return {
        "before": root / "before", "after": root / "after", "inventory": inventory,
        "source_sha256": digest(encode(inventory)),
        "before_project_sha256": digest(variants["before"]),
        "after_project_sha256": digest(variants["after"]),
        "changes": {"before_goal": list(before_goal), "after_goal": list(after_goal),
                    "dialogue_actor": actor, "dialogue_changed": project["actors"][target].get("dialogue") != message},
    }
