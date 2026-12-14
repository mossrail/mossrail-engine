#!/usr/bin/env python3
"""Resolve revision-pinned local prefab links into an ordinary scene graph v1."""
from __future__ import annotations

import argparse
import base64
import binascii
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

from asset_inventory import InventoryError, descend, file_fd, project_root
from mossrail_document import Fault, address, decode, graph, identifier

SCHEMA = "mossrail.linked-prefabs/v1"
ROOT = Path(__file__).resolve().parents[1]
MANIFEST_BYTES = 512 * 1024
SCENE_BYTES = 8 * 1024 * 1024
BUDGET = 32 * 1024 * 1024
MAX_INSTANCES = 128
MAX_NODES = 16384
SHA = re.compile(r"[a-f0-9]{64}\Z")
PNG_DATA = re.compile(r"data:image/png;base64,[a-zA-Z0-9+/=]+\Z")


def fail(code, message, **fields):
    raise Fault(code, message, **fields)


def need(when, code, message, **fields):
    if not when:
        fail(code, message, **fields)


def fields(obj, required, optional=()):
    need(type(obj) is dict and set(required) <= obj.keys() <= set(required) | set(optional),
         "MR_PREFAB_SCHEMA", "Malformed linked-prefab object.", required=list(required),
         optional=list(optional))


def revision(value):
    need(type(value) is str and SHA.fullmatch(value), "MR_PREFAB_REVISION", "Expected a lowercase SHA-256.")
    return value


def read(root, path, limit):
    *parts, name = address(path)
    with descend(root, parts) as folder, file_fd(folder, name) as (fd, st):
        need(0 < st.st_size <= limit, "MR_PREFAB_LIMIT", "File is empty or exceeds the byte limit.", path=path, limit=limit)
        data = bytearray()
        while len(data) < st.st_size:
            part = os.read(fd, min(256 * 1024, st.st_size - len(data)))
            need(part, "MR_PREFAB_IO", "File changed while it was read.", path=path)
            data.extend(part)
        return bytes(data)


def compact(item, limit=SCENE_BYTES):
    packing = json.JSONEncoder(ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    data = bytearray()
    for segment in packing.iterencode(item):
        encoded = segment.encode("utf-8")
        need(len(encoded) < limit - len(data), "MR_PREFAB_LIMIT", "Output exceeds the byte limit.", limit=limit)
        data.extend(encoded)
    data.append(10)
    return bytes(data)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def scalar(v):
    return type(v) in (int, float) and -1e9 <= v <= 1e9 and math.isfinite(v)


def local(v):
    fields(v, (), ("position", "scale", "rotation_degrees"))
    for key, val in v.items():
        if key == "rotation_degrees":
            valid = scalar(val)
        else:
            valid = type(val) is list and len(val) == 2 and all(scalar(x) for x in val)
        need(valid, "MR_PREFAB_TRANSFORM", "Invalid local transform.", field=key)
    return v


def reference(obj):
    fields(obj, ("path", "sha256"))
    address(obj["path"])
    revision(obj["sha256"])
    return obj


def manifest(root, path):
    obj = decode(read(root, path, MANIFEST_BYTES))
    fields(obj, ("schema", "scene", "instances"))
    need(obj["schema"] == SCHEMA, "MR_PREFAB_SCHEMA", "Unsupported linked-prefab manifest.")
    reference(obj["scene"])
    sources = {obj["scene"]["path"]: obj["scene"]["sha256"]}
    listing = obj["instances"]
    need(type(listing) is list and len(listing) <= MAX_INSTANCES, "MR_PREFAB_LIMIT",
         "Instances must be a list with at most 128 entries.")
    ids = set()
    for row in listing:
        fields(row, ("id", "parent", "source"), ("local",))
        ident = identifier(row["id"])
        if row["parent"] is not None:
            identifier(row["parent"])
        local(row.get("local", {}))
        need(ident not in ids, "MR_PREFAB_COLLISION", "Duplicate instance ID.", id=ident)
        ids.add(ident)
        source = reference(row["source"])
        fname, digest = source["path"], source["sha256"]
        need(fname != obj["scene"]["path"], "MR_PREFAB_CYCLE",
             "A scene cannot also be declared as its own prefab.", path=fname)
        need(sources.setdefault(fname, digest) == digest, "MR_PREFAB_REVISION",
             "One source path cannot be pinned at two revisions in a manifest.", path=fname)
    return obj


def child_id(wrapper, child):
    name = wrapper + "::" + child
    if len(name.encode("utf-8")) <= 128:
        return name
    tail = "::" + sha(name.encode("utf-8"))[:32]
    prefix = wrapper
    while len((prefix + tail).encode("utf-8")) > 128:
        prefix = prefix[:-1]
    return prefix + tail


def prefab_visual(doc, *, branch=False):
    visual = doc.get("visual", {})
    if branch:
        # Camera and tilemap are scene-wide data, not reusable branch-local attributes.
        fields(visual, (), ("sprites", "motion"))
    return visual


def validate_visual(doc):
    """Check branch payloads against the editor's portable sprite/timeline limits."""
    visual = prefab_visual(doc)
    sprites = visual.get("sprites", {})
    need(len(sprites) <= 128, "MR_PREFAB_VISUAL", "A materialized scene exceeds 128 sprite definitions.")
    encoded_bytes = pixels = 0
    for node, item in sprites.items():
        fields(item, ("data", "frame_width", "frame_height", "frames", "fps", "pivot"))
        data = item["data"]
        need(type(data) is str and PNG_DATA.fullmatch(data), "MR_PREFAB_VISUAL", "Sprite is not an inline PNG.", id=node)
        try:
            header = base64.b64decode(data[22:62], validate=True)
        except binascii.Error:
            header = b""
        need(header.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\x0dIHDR") and len(header) >= 24,
             "MR_PREFAB_VISUAL", "Missing PNG header.", id=node)
        w, h = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
        encoded_bytes += len(data)
        pixels += w * h
        need(1 <= w <= 4096 and 1 <= h <= 4096 and w*h <= 4_000_000 and
             encoded_bytes <= 5_500_000 and pixels <= 8_000_000,
             "MR_PREFAB_VISUAL", "Inline sprite data exceeds the editor limits.", id=node)
        fw, fh, n, fps = (item[key] for key in ("frame_width", "frame_height", "frames", "fps"))
        need(type(fw) is int and type(fh) is int and 1 <= fw <= 2048 and 1 <= fh <= 2048 and
             type(n) is int and 1 <= n <= min(120, (w//fw)*(h//fh)) and type(fps) is int and 1 <= fps <= 30,
             "MR_PREFAB_VISUAL", "Spritesheet dimensions, frames or timing are invalid.", id=node)
        pivot = item["pivot"]
        need(type(pivot) is list and len(pivot) == 2 and all(scalar(x) for x in pivot),
             "MR_PREFAB_VISUAL", "Sprite pivot is invalid.", id=node)
    if "motion" not in visual:
        return
    motion = visual["motion"]
    fields(motion, ("duration", "tracks"))
    duration = motion["duration"]
    need(scalar(duration) and .05 <= duration <= 120, "MR_PREFAB_VISUAL", "Invalid timeline duration.")
    total = 0
    for node, poses in motion["tracks"].items():
        need(type(poses) is list and len(poses) <= 128, "MR_PREFAB_VISUAL", "Too many poses for a node.", id=node)
        total += len(poses)
        need(total <= 2048, "MR_PREFAB_VISUAL", "Too many poses in the materialized scene.")
        previous = -1
        for key in poses:
            fields(key, ("t", "local"))
            t = key["t"]
            need(scalar(t) and 0 <= t <= duration and previous < t,
                 "MR_PREFAB_VISUAL", "Pose timing is invalid.", id=node)
            local(key["local"])
            previous = t


class Loader:
    def __init__(self, root, engine):
        self.root = root
        self.engine = engine
        self.cache = {}
        self.used = 0

    def check(self, path, expected=None):
        if path not in self.cache:
            raw = read(self.root, path, SCENE_BYTES)
            digest = sha(raw)
            if expected is not None:
                self.match(path, expected, digest)
            self.used += len(raw)
            need(self.used <= BUDGET, "MR_PREFAB_LIMIT", "Linked input budget exceeded.")
            doc, world = graph(self.engine, raw)
            validate_visual(doc)
            self.cache[path] = (digest, len(raw), doc, world)
        entry = self.cache[path]
        if expected is not None:
            self.match(path, expected, entry[0])
        return entry

    @staticmethod
    def match(path, expected, actual):
        need(expected == actual, "MR_PREFAB_DRIFT", "A linked source changed after it was pinned.",
             path=path, expected=expected, actual=actual)

    def build(self, definition):
        _, estimated, base, base_world = self.check(**pin_args(definition["scene"]))
        base_ids = {entry["id"] for entry in base_world}
        used = set(base_ids)
        nodes = list(base["nodes"])
        visuals = dict(prefab_visual(base))
        sprites = dict(visuals.get("sprites", {}))
        motion = visuals.get("motion")
        duration = motion["duration"] if motion else None
        tracks = dict(motion["tracks"]) if motion else {}
        instances = []
        for inst in definition["instances"]:
            ident, parent, source = inst["id"], inst["parent"], inst["source"]
            need(parent is None or parent in base_ids, "MR_PREFAB_PARENT", "Instance parent must be in the base scene.", id=ident)
            need(ident not in used, "MR_PREFAB_COLLISION", "Instance ID conflicts with a materialized ID.", id=ident)
            used.add(ident)
            _, size, branch, branch_world = self.check(**pin_args(source))
            estimated += size
            need(estimated <= BUDGET, "MR_PREFAB_LIMIT", "Expanded prefab input budget exceeded.")
            need(len(nodes) + 1 + len(branch_world) <= MAX_NODES, "MR_PREFAB_LIMIT", "Expanded scene exceeds the node limit.")
            fields(branch, ("version", "nodes"), ("visual",))
            roots = [node["id"] for node in branch_world if node["parent"] is None]
            need(len(roots) == 1, "MR_PREFAB_ROOT", "A linked prefab must have exactly one root.", path=source["path"])
            remap = {old["id"]: child_id(ident, old["id"]) for old in branch_world}
            nodes.append({"id": ident, "parent": parent, "local": inst.get("local", {})})
            for old in branch["nodes"]:
                fields(old, ("id",), ("parent", "local", "collider2d"))
                node_id = remap[old["id"]]
                need(node_id not in used, "MR_PREFAB_COLLISION",
                     "A namespaced node collides with another scene ID.", id=node_id)
                used.add(node_id)
                ancestor = remap[old["parent"]] if old.get("parent") is not None else ident
                nodes.append({**old, "id": node_id, "parent": ancestor})
            v = prefab_visual(branch, branch=True)
            sprites.update({remap[key]: value for key, value in v.get("sprites", {}).items()})
            if "motion" in v:
                next_duration = v["motion"]["duration"]
                duration = next_duration if duration is None else max(duration, next_duration)
                tracks.update({remap[key]: value for key, value in v["motion"]["tracks"].items()})
            instances.append({"id": ident, "source": source, "root": remap[roots[0]], "instances_nodes": len(remap)})
        out = {**base, "nodes": nodes}
        if sprites or "sprites" in visuals:
            visuals["sprites"] = sprites
        if duration is not None:
            visuals["motion"] = {"duration": duration, "tracks": tracks}
        if visuals or "visual" in base:
            out["visual"] = visuals
        validate_visual(out)
        payload = compact(out)
        graph(self.engine, payload)  # Validate the actual expanded scene, including world AABB limits.
        return payload, instances


def pin_args(source):
    return {"path": source["path"], "expected": source["sha256"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path("."))
    parser.add_argument("--engine", type=Path, default=ROOT/"build/engine", help="Trusted local C++ engine executable")
    sub = parser.add_subparsers(dest="command", required=True)
    pin = sub.add_parser("pin")
    pin.add_argument("path")
    for name in ("validate", "materialize", "repin"):
        p = sub.add_parser(name)
        p.add_argument("manifest")
        if name == "repin":
            p.add_argument("--path", required=True)
            p.add_argument("--expect-old", required=True)
    args = parser.parse_args(argv)
    try:
        with project_root(args.workspace) as root:
            loader = Loader(root, args.engine.absolute())
            if args.command == "pin":
                digest, _, _, _ = loader.check(args.path)
                data = compact({"path": args.path, "sha256": digest})
            else:
                obj = manifest(root, args.manifest)
                if args.command == "repin":
                    expected = revision(args.expect_old)
                    refs = [t for t in [obj["scene"], *(i["source"] for i in obj["instances"])] if t["path"] == args.path]
                    need(refs and all(r["sha256"] == expected for r in refs), "MR_PREFAB_REVISION",
                         "Re-pin requires a linked path and the exact previous manifest hash.", path=args.path)
                    digest, _, _, _ = loader.check(args.path)
                    for ref in refs:
                        ref["sha256"] = digest
                scene, instances = loader.build(obj)
                if args.command == "materialize":
                    data = scene
                elif args.command == "repin":
                    data = compact(obj, MANIFEST_BYTES)
                else:
                    data = compact({"ok": True, "schema": "mossrail.linked-prefabs-report/v1",
                                    "scene": obj["scene"], "linked": instances,
                                    "materialized_bytes": len(scene), "materialized_sha256": sha(scene)})
            sys.stdout.buffer.write(data)
        return 0
    except Fault as e:
        diagnostic = e.data
    except InventoryError as e:
        diagnostic = {"code": e.code, "message": str(e), "path": e.path}
    except (OSError, UnicodeError, ValueError, RecursionError) as e:
        diagnostic = {"code": "MR_PREFAB_IO", "message": str(e)[:220]}
    print(json.dumps({"ok": False, "diagnostic": diagnostic}, ensure_ascii=True), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
