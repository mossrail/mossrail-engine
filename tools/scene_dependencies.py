#!/usr/bin/env python3
"""Read-only, bounded, typed dependency graph for Mossrail authoring scenes."""
import argparse
from collections import defaultdict
import errno
import hashlib
import json
import os
import stat
import sys

sys.dont_write_bytecode = True
from asset_inventory import (
    InventoryError, PRIVATE_NAMES, PRIVATE_SUFFIXES, descend, file_fd,
    project_root, relparts,
)

VERSION = "mossrail.scene-dependencies/v1"
DOCUMENTS = frozenset({"scene", "studio", "rig", "sprite", "font", "interface", "prefab",
                       "workshop-world", "workshop-input"})
MAX_DOCUMENT = 2 * 1024 * 1024
MAX_TARGET = 64 * 1024 * 1024
MAX_INPUT = 128 * 1024 * 1024
MAX_NODES = 1024
MAX_EDGES = 4096
MAX_DEPTH = 32
FORMATS = {
    "sprite": {"json"}, "audio-wav": {"wav"}, "image-png": {"png"},
    "gameplay-project": {"json", "toml"},
}


def strict_json(raw):
    def fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def nonfinite(_):
        raise ValueError("nonstandard JSON number")

    return json.loads(raw.decode("utf-8"), object_pairs_hook=fields, parse_constant=nonfinite)


def pointer(parts):
    return "".join("/" + str(i).replace("~", "~0").replace("/", "~1") for i in parts)


def ref_path(raw):
    parts = relparts(raw)
    for item in parts:
        if item.casefold() in PRIVATE_NAMES or any(item.casefold().endswith(s) for s in PRIVATE_SUFFIXES):
            raise InventoryError("MR_DEP_PRIVATE", "Reference to a private path is forbidden.")
    if len(raw) > 1024:
        raise InventoryError("MR_DEP_PATH", "Reference path exceeds 1024 characters.")
    return parts


class Audit:
    def __init__(self, root, maximum_nodes, maximum_edges, maximum_bytes):
        self.root = root
        self.maximum_nodes, self.maximum_edges, self.maximum_bytes = (
            maximum_nodes, maximum_edges, maximum_bytes)
        self.bytes = 0
        self.nodes = {}
        self.edges = []
        self.errors = []
        self.done = set()
        self.visiting = []
        self.kinds = defaultdict(set)
        self.portable = {}
        self.limit_hit = False

    def error(self, code, file, location, message):
        if len(self.errors) < MAX_EDGES:
            self.errors.append({"code": code, "file": file, "pointer": pointer(location), "message": message})
        else:
            self.limit_hit = True

    def bounded(self, path, location, message):
        if not self.limit_hit:
            self.error("MR_DEP_LIMIT", path, location, message)
        self.limit_hit = True

    def read(self, path, kind):
        if path in self.nodes:
            return self.nodes[path][1]
        if len(self.nodes) >= self.maximum_nodes:
            self.bounded(path, (), "Node count budget exceeded.")
            return None
        parts = ref_path(path)
        with descend(self.root, parts[:-1]) as parent:
            with file_fd(parent, parts[-1]) as (fd, info):
                limit = MAX_DOCUMENT if kind in DOCUMENTS else MAX_TARGET
                if info.st_size > limit:
                    raise InventoryError("MR_DEP_TARGET_LIMIT", "File size exceeds its type budget.")
                if self.bytes + info.st_size > self.maximum_bytes:
                    self.bounded(path, (), "Aggregate input byte budget exceeded.")
                    return None
                # Precharge so a concurrently edited/invalid file cannot bypass the global budget.
                self.bytes += info.st_size
                raw = bytearray()
                head = bytearray()
                digest = hashlib.sha256()
                remaining = info.st_size
                while remaining:
                    data = os.read(fd, min(remaining, 256 * 1024))
                    if not data:
                        raise InventoryError("MR_DEP_CHANGED", "File changed while being read.")
                    remaining -= len(data)
                    digest.update(data)
                    if kind in DOCUMENTS:
                        raw.extend(data)
                    if len(head) < 12:
                        head.extend(data[:12 - len(head)])
        if kind == "image-png" and not head.startswith(b"\x89PNG\r\n\x1a\n"):
            raise InventoryError("MR_DEP_TYPE", "Asset is not a PNG container.")
        if kind == "audio-wav" and (head[:4] != b"RIFF" or head[8:12] != b"WAVE"):
            raise InventoryError("MR_DEP_TYPE", "Asset is not a RIFF/WAVE container.")
        document = strict_json(raw) if kind in DOCUMENTS else None
        if kind in DOCUMENTS and not isinstance(document, dict):
            raise InventoryError("MR_DEP_DOCUMENT", "The referenced document must be a JSON object.")
        if kind in {"scene", "studio", "rig", "font", "interface", "workshop-world"}:
            if type(document.get("version")) is not int or document["version"] != 1:
                raise InventoryError("MR_DEP_DOCUMENT", "This document requires an integer version of 1.")
        required = {
            "scene": ("ticks",), "studio": ("base",), "interface": ("font",),
            "font": ("atlas",), "workshop-world": ("player",),
        }.get(kind, ())
        if any(field not in document for field in required):
            raise InventoryError("MR_DEP_DOCUMENT", "Referenced document is missing a required field for its role.")
        if kind == "sprite" and (
            type(document.get("version")) is not int or document["version"] not in (1, 2)
            or not isinstance(document.get("frames"), list)
        ):
            raise InventoryError("MR_DEP_DOCUMENT", "Sprite document requires version 1 or 2 and a frames array.")
        self.nodes[path] = ({"path": path, "bytes": info.st_size, "sha256": digest.hexdigest()}, document)
        return document

    def target(self, source, loc, raw, kind, resolution_owner=None):
        if self.limit_hit:
            return None
        if len(self.edges) >= self.maximum_edges:
            self.bounded(source, loc, "Edge count budget exceeded.")
            return None
        try:
            parts = ref_path(raw)
            if kind == "rig" and loc == ("extends",) and len(parts) != 1:
                raise InventoryError("MR_DEP_PATH", "Rig inheritance requires a sibling filename.")
            prefix = (resolution_owner or source).rpartition("/")[0]
            target = "/".join(filter(bool, (prefix, *parts)))
            ref_path(target)
            if kind == "gameplay-project":
                target = self.project_manifest(target)
            allowed = FORMATS.get(kind)
            if allowed and target.rpartition(".")[2].lower() not in allowed:
                raise InventoryError("MR_DEP_TYPE", "File extension does not match the referenced asset role.")
        except InventoryError as exc:
            self.error(exc.code, source, loc, str(exc))
            return None
        except OSError as exc:
            self.oserror(exc, source, loc)
            return None
        edge = {"source": source, "pointer": pointer(loc), "target": target, "kind": kind}
        if resolution_owner is not None:
            edge["resolved_from"] = resolution_owner
        self.edges.append(edge)
        return self.visit(target, kind, source, loc)

    def project_manifest(self, path):
        parts = ref_path(path)
        with descend(self.root, parts[:-1]) as parent:
            info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode):
            return path
        with descend(self.root, parts) as folder:
            try:
                os.stat("project.json", dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                manifest = "project.toml"
            else:
                manifest = "project.json"
        return f"{path}/{manifest}"

    def oserror(self, exc, source, loc):
        if exc.errno == errno.ENOENT:
            self.error("MR_DEP_MISSING", source, loc, "Referenced project file does not exist.")
        elif exc.errno in {errno.ELOOP, errno.ENOTDIR}:
            self.error("MR_DEP_UNSAFE", source, loc, "A directory component is a link or not a directory.")
        else:
            self.error("MR_DEP_IO", source, loc, "Referenced project file cannot be read.")

    def visit(self, path, kind, source, loc):
        if len(self.visiting) >= MAX_DEPTH:
            self.bounded(source, loc, "Dependency chain exceeds depth 32.")
            return None
        previous = self.portable.setdefault(path.casefold(), path)
        if previous != path:
            self.error("MR_DEP_CASE_CONFLICT", source, loc, "Multiple declared paths have the same case-folded key.")
        if self.kinds[path] and kind not in self.kinds[path]:
            self.error("MR_DEP_ROLE_CONFLICT", source, loc, "One path is used as incompatible asset types.")
            return None
        self.kinds[path].add(kind)
        if path in self.visiting:
            self.error("MR_DEP_CYCLE", source, loc, "Reference returns to a file already on the current dependency chain.")
            return None
        if path in self.done:
            return self.nodes[path][1]
        try:
            document = self.read(path, kind)
        except InventoryError as exc:
            self.error(exc.code, source, loc, str(exc))
            return None
        except OSError as exc:
            self.oserror(exc, source, loc)
            return None
        except (ValueError, UnicodeError, RecursionError):
            self.error("MR_DEP_DOCUMENT", source, loc, "Cannot parse a strict UTF-8 JSON document.")
            return None
        if self.limit_hit:
            return None
        self.visiting.append(path)
        try:
            if kind in DOCUMENTS:
                self.extract(path, kind, document)
        finally:
            self.visiting.pop()
        self.done.add(path)
        return document

    def walk(self, path, node, route, role, loc=()):
        """Traverse only registered path fields; '*' iterates array indices or object keys."""
        if self.limit_hit:
            return
        if not route:
            if node is not None or role != "music":
                self.target(path, loc, node, role)
            return
        field, *rest = route
        if field == "*":
            if isinstance(node, (dict, list)):
                pairs = sorted(node.items()) if isinstance(node, dict) else enumerate(node)
                for key, child in pairs:
                    if self.limit_hit:
                        break
                    if isinstance(key, str) and (len(key) > 255 or any(0xd800 <= ord(c) <= 0xdfff for c in key)):
                        self.error("MR_DEP_SHAPE", path, loc, "Dependency catalog has an invalid key.")
                        continue
                    self.walk(path, child, rest, role, loc + (key,))
            else:
                self.error("MR_DEP_SHAPE", path, loc, "Dependency list or catalog has an invalid shape.")
        elif isinstance(node, dict):
            if field in node:
                self.walk(path, node[field], rest, role, loc + (field,))
        else:
            self.error("MR_DEP_SHAPE", path, loc, "Dependency object has an invalid shape.")

    def prefabs(self, path, doc):
        catalog = doc.get("prefabs", {})
        if not isinstance(catalog, dict) or len(catalog) > 32:
            self.error("MR_DEP_SHAPE", path, ("prefabs",), "Expected up to 32 named prefabs.")
            return
        definitions = {}
        for key, definition in sorted(catalog.items()):
            if len(key) > 255 or any(0xd800 <= ord(c) <= 0xdfff for c in key):
                self.error("MR_DEP_SHAPE", path, ("prefabs",), "Prefab catalog has an invalid key.")
                continue
            location, owner = ("prefabs", key), path
            if isinstance(definition, str):
                definition_path = "/".join(filter(bool, (path.rpartition("/")[0], definition)))
                definition = self.target(path, location, definition, "prefab")
                if definition is None:
                    continue
                owner, location = definition_path, ()
            if not isinstance(definition, dict):
                self.error("MR_DEP_SHAPE", owner, location, "Expected a prefab object.")
                continue
            definitions[key] = (definition, owner, location)
            if "rig" in definition:
                # External prefab values merge into the scene and use the scene directory.
                self.target(owner, location + ("rig",), definition["rig"], "rig",
                            resolution_owner=path if owner != path else None)
        for key in sorted(definitions):
            seen = {key}
            name = key
            while name in definitions:
                definition, owner, location = definitions[name]
                if "extends" not in definition:
                    break
                parent = definition["extends"]
                if not isinstance(parent, str) or parent not in catalog:
                    self.error("MR_DEP_PREFAB", owner, location + ("extends",), "Prefab base is not in the scene catalog.")
                    break
                if parent in seen:
                    self.error("MR_DEP_CYCLE", owner, location + ("extends",), "Prefab inheritance is cyclic.")
                    break
                seen.add(parent)
                name = parent
        actors = doc.get("actors", [])
        if isinstance(actors, list):
            for index, actor in enumerate(actors):
                if isinstance(actor, dict) and "prefab" in actor:
                    name = actor["prefab"]
                    if not isinstance(name, str) or name not in catalog:
                        self.error("MR_DEP_PREFAB", path, ("actors", index, "prefab"), "Actor prefab is not in the scene catalog.")

    def extract(self, path, kind, doc):
        fields = {
            "scene": (
                ("layers.*.asset", "sprite"), ("actors.*.rig", "rig"),
                ("font", "font"), ("dialogue_ui.interface", "interface"),
                ("composition.families.*.*", "sprite"),
                ("audio.music.tracks.*", "music"), ("audio.zones.*.wav", "audio-wav"),
                ("audio.cues.*.*.wav", "audio-wav"), ("audio.cues.*.*.sfx", "sfx"),
                ("replay.project", "gameplay-project"), ("replay.input", "gameplay-input"),
                ("workshop.world", "workshop-world"), ("workshop.input", "workshop-input"),
            ),
            "studio": (
                ("base", "image-png"), ("layers.*.file", "image-png"),
                ("layers.*.stencil", "image-png"), ("layers.*.asset", "sprite"),
                ("interface.file", "interface"),
            ),
            "font": (("atlas", "image-png"),),
            "interface": (("font", "font"), ("images.*", "image-png"), ("skins.*.file", "image-png")),
            "rig": (("extends", "rig"), ("assets.*", "sprite")),
            "workshop-world": (("player.asset", "sprite"), ("player.rig.asset", "rig"),
                               ("tile_layers.*.atlas", "image-png"), ("decals.*.asset", "sprite")),
        }.get(kind, ())
        for route, role in fields:
            self.walk(path, doc, route.split("."), role)
        if kind == "scene" and not self.limit_hit:
            self.prefabs(path, doc)


def bounded_int(maximum):
    def check(raw):
        try:
            n = int(raw)
        except ValueError as exc:
            raise argparse.ArgumentTypeError("expected an integer") from exc
        if not 1 <= n <= maximum:
            raise argparse.ArgumentTypeError(f"expected integer 1..{maximum}")
        return n
    return check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, help="Real project directory, never a symlink.")
    parser.add_argument("--scene", required=True, help="Project-relative POSIX scene path.")
    parser.add_argument("--kind", choices=("scene", "studio"), default="scene", help="Directed stage or studio composition.")
    parser.add_argument("--max-nodes", type=bounded_int(MAX_NODES), default=MAX_NODES)
    parser.add_argument("--max-edges", type=bounded_int(MAX_EDGES), default=MAX_EDGES)
    parser.add_argument("--max-bytes", type=bounded_int(MAX_INPUT), default=MAX_INPUT)
    parser.add_argument("--summary", action="store_true", help="Omit node and edge arrays.")
    args = parser.parse_args()
    audit = Audit(None, args.max_nodes, args.max_edges, args.max_bytes)
    scene = None
    try:
        ref_path(args.scene)
        scene = args.scene
        with project_root(args.root) as root:
            audit.root = root
            audit.visit(scene, args.kind, scene, ())
    except InventoryError as exc:
        audit.error(exc.code, scene, (), str(exc))
    nodes = [dict(audit.nodes[path][0], kind=next(iter(audit.kinds[path]))) for path in sorted(audit.nodes)]
    report = {
        "schema": VERSION, "ok": not audit.errors, "scene": scene,
        "summary": {"nodes": len(nodes), "edges": len(audit.edges), "input_bytes": audit.bytes,
                    "errors": len(audit.errors), "truncated": audit.limit_hit},
        "errors": audit.errors,
    }
    if not args.summary:
        report["nodes"] = nodes
        report["edges"] = sorted(audit.edges, key=lambda item: (item["source"], item["pointer"], item["target"]))
    print(json.dumps(report, ensure_ascii=True, separators=(",", ":"), sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
