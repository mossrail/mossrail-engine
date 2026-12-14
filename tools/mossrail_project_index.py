#!/usr/bin/env python3
"""Bounded, revisioned semantic index for explicitly selected Mossrail project documents."""
import argparse
from collections import OrderedDict, defaultdict
from copy import deepcopy
from contextlib import nullcontext
import hashlib
import json
import os
import stat
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from asset_inventory import CATEGORY, InventoryError, descend, file_fd, project_root, snapshot
from scene_dependencies import pointer, ref_path, strict_json
from mossrail_index_cache import PersistentIndexCache

SCHEMA = "mossrail.project-index/v1"
MAX_SOURCES = 256
MAX_SOURCE = 8 * 1024 * 1024
MAX_BYTES = 32 * 1024 * 1024
MAX_ROWS = 8192
MAX_REFS = 16384
MAX_CACHE_BYTES = 16 * 1024 * 1024
KINDS = {"scene", "project", "document", "node", "component", "actor", "sprite",
         "event", "platform", "asset"}


class IndexErrorReport(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def require(value, code, message):
    if not value:
        raise IndexErrorReport(code, message)


def symbolic(value):
    return (isinstance(value, str) and 0 < len(value) <= 128
            and not any(ord(c) < 32 or ord(c) == 127 or 0xd800 <= ord(c) <= 0xdfff for c in value))


def sid(file, kind, name):
    return kind + ":" + pointer([file, name])


def parse(file, raw):
    """Parse only declarative JSON. Never execute documents or retain payloads in the index."""
    data = strict_json(raw)
    require(isinstance(data, dict), "MR_INDEX_DOCUMENT", "Expected a top-level JSON object.")
    rows, refs, diagnostics = {}, [], []

    def problem(code, loc, description):
        require(len(diagnostics) < MAX_REFS, "MR_INDEX_LIMIT", "Diagnostic count exceeds budget.")
        safe_loc = [x if not isinstance(x, str) or symbolic(x) else "<invalid-key>" for x in loc]
        diagnostics.append({"code": code, "file": file, "pointer": pointer(safe_loc), "message": description})

    def add(kind, name, loc, **meta):
        if not symbolic(name):
            problem("MR_INDEX_SYMBOL", loc, "Invalid or oversized symbol name.")
            return None
        key = sid(file, kind, name)
        if key in rows:
            problem("MR_INDEX_DUPLICATE", loc, "Duplicate symbol in this document.")
            return key
        require(len(rows) < MAX_ROWS, "MR_INDEX_LIMIT", "Symbol count exceeds budget.")
        rows[key] = {"id": key, "kind": kind, "name": name, "file": file,
                     "pointer": pointer(loc), "meta": meta}
        return key

    def edge(src, role, loc, *, target_id=None, raw_path=None):
        if src is None:
            return
        require(len(refs) < MAX_REFS, "MR_INDEX_LIMIT", "Reference count exceeds budget.")
        ref = {"from": src, "role": role, "file": file, "pointer": pointer(loc)}
        if target_id is not None:
            ref["target"] = target_id
        else:
            try:
                parts = ref_path(raw_path)
                path = "/".join(filter(bool, (file.rpartition("/")[0], *parts)))
                ref_path(path)
            except (InventoryError, TypeError, UnicodeError):
                problem("MR_INDEX_REF_PATH", loc, "Path reference is not a permitted relative path.")
                return
            ref["target_file"] = path
        refs.append(ref)

    def bound_keys(item):
        return sorted(k for k in item if symbolic(k))[:16]

    name = file.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    if not symbolic(name):
        name = "source"
    if type(data.get("version")) is int and data["version"] == 1 and isinstance(data.get("nodes"), list):
        doc = add("scene", name, ())
        for i, node in enumerate(data["nodes"]):
            loc = ("nodes", i)
            if not isinstance(node, dict):
                problem("MR_INDEX_SYMBOL", loc, "Expected a node object.")
                continue
            n = node.get("id")
            props = bound_keys(node)
            key = add("node", n, loc, properties=props)
            if key is None:
                continue
            edge(key, "declared-in", loc, target_id=doc)
            parent = node.get("parent")
            if parent is not None:
                if symbolic(parent):
                    edge(key, "parent", (*loc, "parent"), target_id=sid(file, "node", parent))
                else:
                    problem("MR_INDEX_SYMBOL", (*loc, "parent"), "Invalid parent name.")
            if isinstance(node.get("collider2d"), dict):
                c = add("component", n, (*loc, "collider2d"), component="collider2d",
                        properties=bound_keys(node["collider2d"]))
                edge(c, "component-of", (*loc, "collider2d"), target_id=key)
        visual = data.get("visual")
        sprites = visual.get("sprites") if isinstance(visual, dict) else None
        if isinstance(sprites, dict):
            for n, value in sprites.items():
                loc = ("visual", "sprites", n)
                v = add("sprite", n, loc, properties=bound_keys(value) if isinstance(value, dict) else [])
                if v:
                    edge(v, "sprite-of", loc, target_id=sid(file, "node", n))
        motion = visual.get("motion") if isinstance(visual, dict) else None
        tracks = motion.get("tracks") if isinstance(motion, dict) else None
        if isinstance(tracks, dict):
            for n, value in tracks.items():
                loc = ("visual", "motion", "tracks", n)
                if symbolic(n):
                    edge(doc, "motion-track", loc, target_id=sid(file, "node", n))
    elif (type(data.get("version")) is int and data["version"] == 1
          and data.get("genre") in ("topdown-rpg", "platformer", "roguelike")):
        doc = add("project", name, (), genre=data["genre"])
        for key in ("collision_scene", "map", "visual_map", "loot"):
            if isinstance(data.get(key), str):
                edge(doc, key, (key,), raw_path=data[key])
        sprites = data.get("sprites")
        if isinstance(sprites, dict):
            for n, value in sprites.items():
                loc = ("sprites", n)
                v = add("sprite", n, loc, inline=isinstance(value, dict))
                if v and isinstance(value, str):
                    edge(v, "sprite-file", loc, raw_path=value)
        actor_rows = [(("player",), data.get("player"))]
        if isinstance(data.get("actors"), list):
            actor_rows.extend((("actors", i), a) for i, a in enumerate(data["actors"]))
        for loc, actor in actor_rows:
            if not isinstance(actor, dict):
                continue
            v = add("actor", actor.get("id", "player" if loc[0] == "player" else None), loc,
                    properties=bound_keys(actor))
            spr = actor.get("sprite")
            if v and symbolic(spr):
                edge(v, "uses-sprite", (*loc, "sprite"), target_id=sid(file, "sprite", spr))
        platforms = data.get("platforms")
        if isinstance(platforms, list):
            for i, value in enumerate(platforms):
                if isinstance(value, dict):
                    add("platform", value.get("id"), ("platforms", i), properties=bound_keys(value))
        for section in ("sfx",):
            if isinstance(data.get(section), dict):
                for n, value in data[section].items():
                    loc = (section, n)
                    v = add("event", n, loc, event_kind=section)
                    if v and isinstance(value, str):
                        edge(v, "sound-config", loc, raw_path=value)
        music = data.get("music")
        tracks = music.get("tracks") if isinstance(music, dict) else None
        if isinstance(tracks, list):
            for i, path in enumerate(tracks):
                if isinstance(path, str):
                    edge(doc, "music-track", ("music", "tracks", i), raw_path=path)
    else:
        add("document", name, (), properties=bound_keys(data))
    return rows, refs, diagnostics


class ProjectIndex:
    """A snapshot per project root, and a bounded parsed-projection LRU across refreshes."""
    def __init__(self, root, *, persistent_cache=False):
        self.root = root
        self.persistent_cache = persistent_cache
        self._cache = OrderedDict()
        self._cache_bytes = 0
        self._state = None

    def _parsed(self, file, raw, revision, disk):
        identity = (file, revision)
        if identity in self._cache:
            self._cache.move_to_end(identity)
            result = self._cache[identity][0]
            if disk:
                disk.remember(file, revision, result)
            return result, True
        projection = disk.get(file, revision) if disk else None
        result = projection if projection is not None else parse(file, raw)
        if disk:
            disk.remember(file, revision, result)
        compact_bytes = len(json.dumps(result, ensure_ascii=True, separators=(",", ":")))
        charge = max(len(raw), compact_bytes * 4)
        if charge <= MAX_CACHE_BYTES:
            while self._cache and self._cache_bytes + charge > MAX_CACHE_BYTES:
                _, (_, cost) = self._cache.popitem(last=False)
                self._cache_bytes -= cost
            while len(self._cache) >= MAX_SOURCES:
                _, (_, cost) = self._cache.popitem(last=False)
                self._cache_bytes -= cost
            self._cache[identity] = result, charge
            self._cache_bytes += charge
        return result, projection is not None

    def refresh(self, sources):
        require(isinstance(sources, (list, tuple)) and 1 <= len(sources) <= MAX_SOURCES,
                "MR_INDEX_ARGUMENT", "Supply one to 256 explicit JSON source paths.")
        for file in sources:
            ref_path(file)
            require(file.endswith(".json"), "MR_INDEX_ARGUMENT", "Only JSON source files are indexed.")
        require(len(set(sources)) == len(sources),
                "MR_INDEX_ARGUMENT", "Source paths must be unique.")
        rows, refs, diagnostics, fingerprints, reused, total = {}, [], [], [], 0, 0
        source_stats = {}
        with project_root(self.root) as root, (
            PersistentIndexCache(root) if self.persistent_cache else nullcontext()
        ) as disk:
            for file in sorted(sources):
                parts = ref_path(file)
                with descend(root, parts[:-1]) as parent:
                    with file_fd(parent, parts[-1]) as (fd, info):
                        total += info.st_size
                        require(info.st_size <= MAX_SOURCE and total <= MAX_BYTES, "MR_INDEX_LIMIT",
                                "Source exceeds the per-file or aggregate byte budget.")
                        source_stats[file] = snapshot(info)
                        raw = bytearray()
                        while len(raw) < info.st_size:
                            chunk = os.read(fd, min(256 * 1024, info.st_size - len(raw)))
                            require(bool(chunk), "MR_INDEX_CHANGED", "Source changed during read.")
                            raw.extend(chunk)
                source_revision = hashlib.sha256(raw).hexdigest()
                fingerprints.append([file, source_revision])
                (r, e, d), warm = self._parsed(file, raw, source_revision, disk)
                reused += int(warm)
                require(len(rows) + len(r) <= MAX_ROWS and len(refs) + len(e) <= MAX_REFS
                        and len(diagnostics) + len(d) <= MAX_REFS,
                        "MR_INDEX_LIMIT", "Index symbol or reference budget exceeded.")
                rows.update(r)
                refs.extend(e)
                diagnostics.extend(d)
            by_document = {r["file"]: r["id"] for r in rows.values()
                           if r["kind"] in {"project", "scene", "document"}}
            asset_facts = {}
            resolved = []
            for ref in refs:
                e = dict(ref)
                if "target_file" in e:
                    path = e["target_file"]
                    if path not in asset_facts:
                        asset_facts[path] = self._asset(root, path)
                    fact, stamp = asset_facts[path]
                    if fact:
                        if e["role"] == "collision_scene" and (path not in by_document
                                or rows[by_document[path]]["kind"] != "scene"):
                            e["status"] = "unindexed" if path not in by_document else "mismatched-kind"
                            diagnostics.append({"code": "MR_INDEX_ROLE", "file": e["file"],
                                                "pointer": e["pointer"],
                                                "message": "Collision reference needs an indexed scene document."})
                        target = by_document.get(path, fact["id"])
                        if target == fact["id"] and target not in rows:
                            require(len(rows) < MAX_ROWS, "MR_INDEX_LIMIT", "Index symbol budget exceeded.")
                            rows[target] = fact
                        e["target"] = target
                    else:
                        e["status"] = stamp
                elif e["target"] not in rows:
                    e["status"] = "missing"
                if "status" not in e:
                    e["status"] = "ok"
                if e["status"] in {"missing", "unsafe"}:
                    require(len(diagnostics) < MAX_REFS, "MR_INDEX_LIMIT", "Diagnostic count exceeds budget.")
                    diagnostics.append({"code": "MR_INDEX_DANGLING", "file": e["file"],
                                        "pointer": e["pointer"], "message": "Target is missing or unsafe."})
                resolved.append(e)
            # Reject mixed generations from a cooperative workspace mid-refresh.
            # Recheck pinned source and asset identities, not just earlier bytes.
            for path, (fact, stamp) in asset_facts.items():
                require(self._asset(root, path)[1] == stamp, "MR_INDEX_CHANGED",
                        "Referenced asset changed during refresh.")
            for file, _ in fingerprints:
                # The first pass verified the exact bytes in file_fd. A second
                # descriptor-based stat detects a replacement across documents.
                parts = ref_path(file)
                with descend(root, parts[:-1]) as parent:
                    with file_fd(parent, parts[-1]) as (_, info):
                        require(snapshot(info) == source_stats[file], "MR_INDEX_CHANGED",
                                "Indexed source changed during refresh.")
            require(len(diagnostics) <= MAX_REFS, "MR_INDEX_LIMIT", "Diagnostic count exceeds budget.")
            diagnostics.extend(self._cycles(resolved, rows))
            require(len(diagnostics) <= MAX_REFS, "MR_INDEX_LIMIT", "Diagnostic count exceeds budget.")
            if disk:
                disk.commit()
            disk_report = disk.report() if disk else None
        asset_revision = [[path, stamp] for path, (_, stamp) in sorted(asset_facts.items())]
        digest = hashlib.sha256(json.dumps([fingerprints, asset_revision], sort_keys=True).encode()).hexdigest()
        old = self._state["revision"] if self._state else None
        self._state = {"rows": rows, "edges": resolved, "diagnostics": diagnostics, "revision": digest}
        return {"schema": SCHEMA, "revision": digest, "changed": digest != old, "sources": len(sources),
                "reused_sources": reused, "symbols": len(rows), "references": len(resolved),
                "diagnostics": len(diagnostics), **({"persistent_cache": disk_report} if disk_report else {})}

    @staticmethod
    def _asset(root, path):
        parts = ref_path(path)
        try:
            with descend(root, parts[:-1]) as parent:
                info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    return None, "unsafe"
        except FileNotFoundError:
            return None, "missing"
        except OSError:
            return None, "unsafe"
        stamp = snapshot(info)
        name = parts[-1]
        return ({"id": sid(path, "asset", name), "kind": "asset", "name": name, "file": path,
                 "pointer": "", "meta": {"category": CATEGORY.get(name.rsplit(".", 1)[-1].lower(), "other"),
                                          "bytes": info.st_size}}, stamp)

    @staticmethod
    def _cycles(edges, rows):
        parent = {e["from"]: e["target"] for e in edges if e["role"] == "parent" and e["status"] == "ok"}
        done, diags = set(), []
        for node in sorted(parent):
            chain, seen = [], set()
            cur = node
            while cur in parent and cur not in done and cur not in seen:
                chain.append(cur)
                seen.add(cur)
                cur = parent[cur]
            if cur in seen:
                row = rows[cur]
                diags.append({"code": "MR_INDEX_PARENT_CYCLE", "file": row["file"],
                              "pointer": row["pointer"], "message": "Scene parent references form a cycle."})
            done.update(chain)
        return diags

    def query(self, *, kind=None, contains="", property_name="", role=None, target=None, incoming=None,
              limit=40, offset=0, expected_revision=None):
        require(self._state is not None, "MR_INDEX_UNINITIALIZED", "Refresh the project index first.")
        require(kind is None or isinstance(kind, str) and kind in KINDS, "MR_INDEX_ARGUMENT", "Unknown symbol kind.")
        require(all(isinstance(v, str) and len(v) <= 128 for v in (contains, property_name))
                and all(v is None or isinstance(v, str) and 0 < len(v) <= 2400 for v in (role, target, incoming)),
                "MR_INDEX_ARGUMENT", "Invalid query filter.")
        require(type(limit) is int and 1 <= limit <= 100 and type(offset) is int and 0 <= offset <= MAX_ROWS,
                "MR_INDEX_ARGUMENT", "Limit and offset fall outside the accepted range.")
        s = self._state
        require(expected_revision is None or s["revision"] == expected_revision, "MR_INDEX_REVISION",
                "Index revision changed; refresh or restart pagination.")
        edges = defaultdict(list)
        for edge in s["edges"]:
            if incoming is not None:
                edges[edge.get("target")].append(edge)
            else:
                edges[edge["from"]].append(edge)
        rows = []
        for row in sorted(s["rows"].values(), key=lambda r: (r["kind"], r["file"], r["name"], r["id"])):
            if kind is not None and kind != row["kind"] or contains.casefold() not in row["name"].casefold():
                continue
            if property_name and property_name not in row["meta"].get("properties", ()):
                continue
            links = [e for e in edges[row["id"]] if (role is None or role == e["role"])
                     and (target is None or target in (e.get("target"), e.get("target_file")))
                     and (incoming is None or incoming in (e["from"], e["file"]))]
            if (role is not None or target is not None or incoming is not None) and not links:
                continue
            rows.append({**row, "reference_count": len(links), "references": links[:8]})
        return deepcopy({"schema": SCHEMA, "revision": s["revision"], "total": len(rows),
                        "next_offset": offset + limit if offset + limit < len(rows) else None,
                        "rows": rows[offset:offset + limit]})

    def diagnostics(self, *, limit=40, offset=0, expected_revision=None):
        require(self._state is not None, "MR_INDEX_UNINITIALIZED", "Refresh the project index first.")
        s = self._state
        require(expected_revision is None or expected_revision == s["revision"], "MR_INDEX_REVISION",
                "Index revision changed; refresh or restart pagination.")
        require(type(limit) is int and 1 <= limit <= 100 and type(offset) is int and 0 <= offset <= MAX_REFS,
                "MR_INDEX_ARGUMENT", "Limit and offset fall outside the accepted range.")
        size = len(s["diagnostics"])
        return deepcopy({"schema": SCHEMA, "revision": s["revision"], "total": size,
                        "next_offset": offset + limit if offset + limit < size else None,
                        "rows": s["diagnostics"][offset:offset + limit]})


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace")
    p.add_argument("--source", action="append", required=True)
    p.add_argument("--kind", choices=sorted(KINDS))
    p.add_argument("--contains", default="")
    p.add_argument("--property", dest="property_name", default="")
    p.add_argument("--role")
    p.add_argument("--target")
    p.add_argument("--incoming")
    p.add_argument("--limit", type=int, default=40)
    p.add_argument("--offset", type=int, default=0)
    p.add_argument("--expected-revision")
    p.add_argument("--diagnostics", action="store_true")
    p.add_argument("--cache", action="store_true", help="explicit local persistent cache (writes workspace metadata)")
    a = vars(p.parse_args(argv))
    index = ProjectIndex(a.pop("workspace"), persistent_cache=a.pop("cache"))
    source = a.pop("source")
    diag = a.pop("diagnostics")
    try:
        ls = index.refresh(source)
        out = (index.diagnostics(**{k: a[k] for k in ("limit", "offset", "expected_revision")})
               if diag else index.query(**a))
        print(json.dumps({"index": ls, **out}, ensure_ascii=True, sort_keys=True))
        return 0
    except (IndexErrorReport, InventoryError) as exc:
        out = {"code": exc.code, "message": str(exc)}
    except (UnicodeError, RecursionError, ValueError, TypeError):
        out = {"code": "MR_INDEX_DOCUMENT", "message": "Source is not valid bounded declarative JSON."}
    except OSError:
        out = {"code": "MR_INDEX_SOURCE", "message": "Cannot read a selected source without following links."}
    print(json.dumps({"error": out}, sort_keys=True), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
