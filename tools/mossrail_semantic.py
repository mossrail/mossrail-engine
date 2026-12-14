"""Join bounded Mossrail source, docs and scene projections for agent queries."""
from collections import defaultdict
import hashlib
from pathlib import PurePosixPath
import re
import time

from mossrail_document import Fault, encode

SCHEMA = "mossrail.semantic/v1"
MAX_ROWS = 12000
MAX_EDGES = 20000
REVISION = re.compile(r"[a-f0-9]{64}")
CODE = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx"}


def require(ok, code, message):
    if not ok:
        raise Fault(code, message)


def project_file(path, text):
    suffix = PurePosixPath(path).suffix.lower()
    if suffix in CODE:
        from mossrail_semantic_code import parse_source
        return {"family": "code", "value": parse_source(path, text)}
    if suffix in {".md", ".markdown", ".txt"}:
        from mossrail_semantic_docs import parse
        return {"family": "docs", "value": parse(path, text.encode("utf-8"))}
    # JSON is explicitly selected; the graph linking pass owns JSON diagnostics.
    return {"family": "graph", "value": text} if suffix == ".json" else {"family": "opaque", "value": None}


def projection_parts(result):
    if isinstance(result, (tuple, list)):
        return result
    return (result.get("rows", result.get("symbols", result.get("nodes", []))),
            result.get("edges", result.get("refs", result.get("relations", []))),
            result.get("diagnostics", []))


def combine(parts):
    rows, edges, diagnostics = {}, [], []
    for result in parts:
        batch_rows, batch_edges, batch_diagnostics = projection_parts(result)
        if isinstance(batch_rows, dict):
            batch_rows = batch_rows.values()
        for row in batch_rows:
            uid = row.get("id")
            if not isinstance(uid, str) or not uid:
                continue
            require(uid not in rows, "MR_SEMANTIC_ID", "Semantic projections yielded a duplicate ID.")
            rows[uid] = dict(row)
        for edge in batch_edges:
            src = edge.get("from", edge.get("source"))
            role = edge.get("role", edge.get("kind"))
            if isinstance(src, str) and isinstance(role, str):
                edges.append({**edge, "from": src, "role": role})
        diagnostics.extend(batch_diagnostics)
        require(len(rows) <= MAX_ROWS and len(edges) <= MAX_EDGES and len(diagnostics) <= MAX_EDGES,
                "MR_SEMANTIC_LIMIT", "Semantic projection exceeds its record budget.")
    return rows, edges, diagnostics


def asset_scope(root, candidates, explicit):
    from asset_inventory import CATEGORY, InventoryError, project_root
    from mossrail_project_index import ProjectIndex
    from scene_dependencies import ref_path
    from mossrail_semantic_sources import private_component

    def eligible(path):
        try:
            parts = ref_path(path)
            return (not any(part.startswith(".") or private_component(part) for part in parts)
                    and (PurePosixPath(path).suffix.lower()[1:] in CATEGORY or path.lower().endswith(".mml")))
        except (InventoryError, TypeError, ValueError, UnicodeError):
            return False

    require(all(eligible(path) for path in explicit) and len(set(explicit)) == len(explicit),
            "MR_SEMANTIC_ASSET", "Assets must be unique, relative, and use a known media extension.")
    paths = sorted(set(explicit) | {x for x in candidates if eligible(x)})
    require(len(paths) <= 1024, "MR_SEMANTIC_LIMIT", "Asset verification exceeds 1024 references.")
    present, facts, stamps = {}, {}, []
    with project_root(root) as fd:
        for path in paths:
            row, stamp = ProjectIndex._asset(fd, path)
            if row:
                present[path] = "music" if path.lower().endswith(".mml") else row["meta"]["category"]
                facts[path] = row
            stamps.append([path, stamp])
    return present, facts, stamps


def materialize(root, snapshot, assets):
    from mossrail_semantic_code import link_projections
    from mossrail_semantic_docs import heading_id
    from mossrail_semantic_graph import project
    code, graph, parts = {}, {}, []
    for entry in snapshot["files"]:
        path = entry["path"]
        projection = entry["projection"]
        if projection["family"] == "docs":
            parts.append(projection["value"])
        elif projection["family"] == "code":
            code[path] = projection["value"]
        elif projection["family"] == "graph":
            graph[path] = projection["value"].encode("utf-8")
    if code:
        parts.append(link_projections(code))
    first_graph = project(graph) if graph else None
    doc_targets = [e.get("target_file") for r in parts for e in projection_parts(r)[1] if isinstance(e.get("target_file"),str)]
    graph_targets = [e.get("target_file") for e in projection_parts(first_graph)[1] if isinstance(e.get("target_file"),str)] if first_graph else []
    present, facts, stamps = asset_scope(root, doc_targets + graph_targets, assets)
    graph_projection = project(graph, asset_kinds=present) if first_graph is not None else {}
    if graph_projection:
        parts.append(graph_projection)
    rows, edges, diagnostics = combine(parts)
    seen_files = {row.get("file") for row in rows.values() if row.get("kind") in {"source","document","scene","project","file"}}
    for entry in snapshot["files"]:
        path = entry["path"]
        if path not in seen_files:
            uid = f"semantic-file:{path}"
            rows[uid] = {"id":uid,"kind":"source","name":PurePosixPath(path).name,"file":path,"line":1,
                         "meta":{"bytes":entry["bytes"],"family":entry["projection"]["family"]}}
    present_rows = {(row.get("file"), row.get("kind")) for row in rows.values()}
    for path, row in facts.items():
        if (path,"asset") not in present_rows:
            rows[row["id"]] = row
    files = {}
    for uid, row in sorted(rows.items()):
        if row.get("kind") in {"document", "source", "scene", "project", "asset", "file"}:
            files.setdefault(row.get("file"), uid)
    edge_keys = set()
    resolved = []
    for e in edges:
        path = e.get("target_file")
        if path and e.get("role") in {"doc-link", "doc-code", "doc-asset", "doc-file"}:
            anchor = e.get("target_anchor")
            known = heading_id(path, anchor) if anchor else files.get(path)
            if known in rows:
                e["target"] = known
                e["status"] = "ok"
            elif path in files and anchor:
                e["status"] = "missing-anchor"
                diagnostics.append({"code": "MR_SEMANTIC_DOC_ANCHOR", "file": e.get("file"),
                                    "line": e.get("line"), "message": "Anchor absent in the indexed document."})
            elif e.get("status") is None:
                e["status"] = "unindexed"
        key = hashlib.sha256(encode(e)).digest()
        if key not in edge_keys:
            resolved.append(e)
            edge_keys.add(key)
    linked = {e.get("target") for e in resolved if e.get("status") in {"ok","unverified-kind"}}
    scoped_unused = {r["id"] for r in graph_projection.get("unused_within_scope", [])}
    explicitly_available = {uid for uid, row in rows.items() if row.get("kind") == "asset" and row.get("file") in assets}
    for uid in (scoped_unused | explicitly_available) - linked:
        if uid in rows:
            rows[uid]["meta"] = {**rows[uid].get("meta", {}), "usage": "unused-within-scope"}
    require(len(rows) <= MAX_ROWS and len(diagnostics) <= MAX_EDGES, "MR_SEMANTIC_LIMIT",
            "Semantic rows or diagnostics exceed their budget.")
    return rows, resolved, diagnostics, stamps


def page(revision, records, limit, offset, max_bytes, *, extra):
    result = {"schema": SCHEMA, "revision": revision, "total": len(records),
              "next_offset": None, "rows": [], **extra}
    for i in range(offset, min(offset + limit, len(records))):
        result["rows"].append(records[i])
        result["next_offset"] = i+1 if i+1 < len(records) else None
        if len(encode(result)) > max_bytes:
            result["rows"].pop()
            result["next_offset"] = i
            require(result["rows"], "MR_SEMANTIC_BUDGET", "One result exceeds the byte budget; narrow the filter or increase it.")
            break
    require(len(encode(result)) <= max_bytes, "MR_SEMANTIC_BUDGET", "The response envelope exceeds the byte budget.")
    return result


def find(rows, edges, *, kind=None, contains="", property_name=None, purpose=None,
         role=None, target=None, incoming=None, usage=None):
    by_id = defaultdict(list)
    for edge in edges:
        by_id[edge.get("target") if incoming else edge["from"]].append(edge)
    result = []
    for row in sorted(rows.values(), key=lambda x: (x.get("kind",""), x.get("file",""), x.get("name",""), x["id"])):
        meta = row.get("meta") or {}
        if kind and row["kind"] != kind:
            continue
        if contains.casefold() not in row.get("name","").casefold() and contains.casefold() not in row.get("qualified","").casefold():
            continue
        if usage and meta.get("usage") != usage:
            continue
        if property_name and property_name not in meta.get("properties", ()):
            continue
        objective = row.get("purpose", meta.get("purpose", ""))
        if purpose and (not isinstance(objective, str) or purpose.casefold() not in objective.casefold()):
            continue
        links = [e for e in by_id[row["id"]] if (not role or e["role"] == role)
                 and (not target or target in (e.get("target"), e.get("target_file"), e.get("name")))
                 and (not incoming or incoming in (e["from"], e.get("file")))]
        if (role or target or incoming) and not links:
            continue
        result.append({**row, "reference_count": len(links), "references": links[:4]})
    return result


def manifest(view, revision, stamps):
    fingerprints = {"source:" + row["path"]: row["sha256"] for row in view["files"]}
    for path, stamp in stamps:
        fingerprints["asset:" + path] = hashlib.sha256(encode(stamp)).hexdigest()
    return {"schema": SCHEMA, "record": "fingerprints", "revision": revision,
            "files": dict(sorted(fingerprints.items()))}


def read_manifest(root, path):
    from asset_inventory import descend, file_fd, project_root
    from scene_dependencies import strict_json
    from mossrail_semantic_sources import declaration
    import os
    parts = declaration(path)
    require(parts and path.endswith(".json"), "MR_SEMANTIC_BASELINE", "Select a relative fingerprint JSON file.")
    with project_root(root) as fd, descend(fd, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (reader, info):
        require(info.st_size <= 131072, "MR_SEMANTIC_LIMIT", "Fingerprint baseline exceeds 128 KiB.")
        data = bytearray()
        while len(data) <= 131072:
            block = os.read(reader, min(16384, 131073-len(data)))
            if not block:
                break
            data.extend(block)
        require(len(data) == info.st_size, "MR_SEMANTIC_BASELINE", "Fingerprint baseline changed during read.")
    try:
        before = strict_json(data)
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise Fault("MR_SEMANTIC_BASELINE", "Invalid fingerprint JSON.") from exc
    require(isinstance(before, dict) and before.get("schema") == SCHEMA and before.get("record") == "fingerprints"
            and isinstance(before.get("files"),dict) and isinstance(before.get("revision"),str)
            and REVISION.fullmatch(before["revision"]),
            "MR_SEMANTIC_BASELINE", "Baseline is not a semantic fingerprint manifest.")
    for label, digest in before["files"].items():
        prefix, sep, item = label.partition(":")
        require(sep and prefix in {"source","asset"} and declaration(item)
                and isinstance(digest,str) and REVISION.fullmatch(digest),
                "MR_SEMANTIC_BASELINE", "Invalid fingerprint entry.")
    return before


def run(root, *, source, asset=None, expected_revision=None, wait_ms=None, limit=30, offset=0,

        max_bytes=16000, diagnostics=False, fingerprints=False, baseline=None, **filters):
    from mossrail_semantic_sources import SourceTree, SemanticSourceError
    from mossrail_project_index import IndexErrorReport
    from mossrail_semantic_code import SemanticCodeError
    from mossrail_semantic_docs import SemanticDocError
    from asset_inventory import InventoryError
    require(1 <= limit <= 100 and 0 <= offset <= MAX_EDGES and 1024 <= max_bytes <= 131072,
            "MR_SEMANTIC_ARGUMENT", "Use limit 1..100, max-bytes 1024..131072 and a nonnegative offset.")
    require(not (fingerprints and baseline) and not ((fingerprints or baseline) and (wait_ms is not None or diagnostics)),
            "MR_SEMANTIC_ARGUMENT", "Fingerprint output, diff, diagnostics and live watching are separate modes.")
    require(expected_revision is None or REVISION.fullmatch(expected_revision),
            "MR_SEMANTIC_ARGUMENT", "Expected revision must be a SHA-256 value.")
    require(wait_ms is None or 100 <= wait_ms <= 15000 and expected_revision and offset == 0,
            "MR_SEMANTIC_ARGUMENT", "Automatic refresh requires --expected-revision, offset zero and 100..15000 ms.")
    require(all(v is None or isinstance(v,str) and len(v) <= 2048 for v in filters.values()),
            "MR_SEMANTIC_ARGUMENT", "Semantic filter is too long.")
    try:
        tree = SourceTree(root, project_file)
        def refresh():
            view = tree.refresh(source)
            rows, edges, problems, stamps = materialize(root, view, asset or [])
            revision = hashlib.sha256(encode([SCHEMA, view["revision"], stamps])).hexdigest()
            return view, rows, edges, problems, revision, stamps

        view, rows, edges, problems, revision, stamps = refresh()
        started_at_expected = revision == expected_revision
        starting_assets = dict(stamps)
        if wait_ms is not None:
            deadline = time.monotonic() + wait_ms / 1000
            while revision == expected_revision and time.monotonic() < deadline:
                time.sleep(min(0.15, max(0, deadline - time.monotonic())))
                try:
                    view, rows, edges, problems, revision, stamps = refresh()
                except SemanticSourceError as exc:
                    if exc.code != "MR_SEMANTIC_CHANGED" or time.monotonic() >= deadline:
                        raise
            if revision == expected_revision:
                return {"schema": SCHEMA, "revision": revision, "changed": False}
        elif expected_revision is not None:
            require(revision == expected_revision, "MR_SEMANTIC_REVISION",
                    "Index revision changed; refresh before continuing pagination.")
    except (SemanticSourceError, IndexErrorReport, SemanticCodeError, SemanticDocError, InventoryError) as exc:
        raise Fault(getattr(exc, "code", "MR_SEMANTIC_SOURCE"), str(exc)) from exc
    if fingerprints or baseline is not None:
        current = manifest(view, revision, stamps)
        if fingerprints:
            require(len(encode(current)) <= max_bytes, "MR_SEMANTIC_BUDGET", "Fingerprint manifest exceeds the byte budget.")
            return current
        try:
            previous = read_manifest(root, baseline)
        except (InventoryError, SemanticSourceError) as exc:
            raise Fault(exc.code, str(exc)) from exc
        was, now = previous["files"], current["files"]
        differences = []
        for key in sorted(set(was)|set(now)):
            if was.get(key) == now.get(key):
                continue
            source_kind, _, path = key.partition(":")
            differences.append({"file":path, "family":source_kind,
                "change":"added" if key not in was else "removed" if key not in now else "modified"})
        return page(revision,differences,limit,offset,max_bytes,
                    extra={"baseline_revision":previous["revision"], "record":"file-delta"})
    entries = (sorted(problems, key=lambda x: (x.get("file") or "", x.get("line") or 0, x.get("code") or ""))
               if diagnostics else find(rows, edges, **filters))
    extra = {"sources": len(view["files"]), "symbols": len(rows), "relationships": len(edges),
             "diagnostics": len(problems), "reused_sources": view["reused"]}
    if wait_ms is not None:
        extra["changed"] = True
        extra["file_delta_known"] = started_at_expected
        extra["changed_files"] = view["changed"][:16] if started_at_expected else []
        extra["removed_files"] = view["removed"][:16] if started_at_expected else []
        current_assets = dict(stamps)
        extra["changed_assets"] = [p for p in sorted(set(starting_assets)|set(current_assets))
                                   if starting_assets.get(p) != current_assets.get(p)][:16] if started_at_expected else []
    return page(revision, entries, limit, offset, max_bytes, extra=extra)
