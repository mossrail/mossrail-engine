"""Preview or stage a deterministic reachable-only archive without editing sources."""
from collections import deque
import gzip
from hashlib import sha256
import io
import os
from pathlib import PurePosixPath
import re
import tarfile

from asset_inventory import (InventoryError, PRIVATE_NAMES, PRIVATE_SUFFIXES,
                             descend, file_fd, project_root, relparts)
from mossrail_document import fail, write_new

PLAN = "mossrail.optimize-prune/v1"
MAX_FILES = 256
MAX_FILE = 16 * 1024 * 1024
MAX_TOTAL = 32 * 1024 * 1024
HASH = re.compile(r"[0-9a-f]{64}\Z")
PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}\Z")
CXX = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".inc", ".inl"}
INCLUDE = re.compile(rb'^[ \t]*#[ \t]*(?:include|include_next|import)\s+(.+)$', re.MULTILINE)
QUOTED = re.compile(rb'^"([^"\r\n]+)"')
ANGLED = re.compile(rb'^<([^>\r\n]+)>')


def need(ok, msg, code="MR_OPTIMIZE_PRUNE"):
    if not ok:
        fail(code, msg)


def path_parts(path):
    need(type(path) is str and 1 <= len(path) <= 100, "Expected a bounded portable relative file name.")
    try:
        parts = relparts(path)
    except InventoryError:
        fail("MR_OPTIMIZE_PRUNE_PATH", "Archive selection must remain within the project.")
    need(all(PART.fullmatch(p) and not p.endswith(".") and p.casefold() not in PRIVATE_NAMES
             and not any(p.casefold().endswith(ext) for ext in PRIVATE_SUFFIXES) for p in parts),
         "Refusing nonportable or private archive path.", "MR_OPTIMIZE_PRUNE_PATH")
    return parts


def names(paths, what, minimum=0):
    need(type(paths) is list and minimum <= len(paths) <= MAX_FILES, f"Invalid bounded {what}.")
    for path in paths:
        path_parts(path)
    need(len(paths) == len(set(paths)), f"Duplicate {what}.")
    return paths


def manifest(spec):
    fields = {"schema", "entrypoints", "inputs"}
    need(type(spec) is dict and fields <= spec.keys() <= fields | {"output", "scene_roots"}
         and spec["schema"] == PLAN and type(spec["inputs"]) is list
         and 1 <= len(spec["inputs"]) <= MAX_FILES, "Expected a bounded prune plan v1.")
    entrypoints = names(spec["entrypoints"], "entrypoints", 1)
    scene_roots = names(spec.get("scene_roots", []), "scene roots")
    out = spec.get("output")
    if out is not None:
        path_parts(out)
    index = {}
    folded = set()
    for row in spec["inputs"]:
        need(type(row) is dict and row.keys() == {"path", "sha256", "deps", "kind"},
             "Expected a path, input pin, explicit dependency list and input kind.")
        path = row["path"]
        path_parts(path)
        need(path.casefold() not in folded and type(row["sha256"]) is str and HASH.fullmatch(row["sha256"])
             and type(row["kind"]) is str and row["kind"] in ("code", "asset", "artifact"),
             "Duplicate archive member or invalid SHA-256/kind.")
        folded.add(path.casefold())
        names(row["deps"], "dependencies")
        index[path] = row
    for path in sorted(folded):
        prefixes = path.split("/")[:-1]
        need(all("/".join(prefixes[:i]) not in folded for i in range(1, len(prefixes)+1)),
             "Overlapping portable file and directory names.")
    need(all(p in index for p in [*entrypoints, *scene_roots]) and all(
        p in index for row in index.values() for p in row["deps"]),
        "Entry points and dependencies must name pinned archive inputs.", "MR_OPTIMIZE_PRUNE_DEPENDENCY")
    need(out is None or not any(p == out.casefold() or p.startswith(out.casefold() + "/")
                                or out.casefold().startswith(p + "/") for p in folded),
         "Staging directory may not overlap archive inputs.")
    return index, entrypoints, scene_roots, out


def payloads(fd, index):
    result, modes, total = {}, {}, 0
    for path, row in sorted(index.items()):
        parts = path_parts(path)
        try:
            with descend(fd, parts[:-1]) as folder, file_fd(folder, parts[-1]) as (source, info):
                need(0 <= info.st_size <= min(MAX_FILE, MAX_TOTAL-total),
                     "Archive input exceeds bounded file or aggregate size.", "MR_OPTIMIZE_PRUNE_LIMIT")
                with io.open(source, "rb", closefd=False) as stream:
                    raw = stream.read(info.st_size+1)
                need(len(raw) == info.st_size and sha256(raw).hexdigest() == row["sha256"],
                     "An input no longer matches the reviewed SHA-256.", "MR_OPTIMIZE_PRUNE_PIN")
        except (InventoryError, OSError):
            fail("MR_OPTIMIZE_PRUNE_PATH", "Cannot read a non-linked project input.")
        result[path] = raw
        modes[path] = 0o755 if info.st_mode & 0o111 else 0o644
        total += len(raw)
    return result, modes


def add_includes(path, raw, index, dependencies):
    if PurePosixPath(path).suffix.lower() not in CXX:
        return
    # Inspect both conditional arms. Concatenation covers preprocessor line
    # splicing without evaluating project code, macros, or toolchain hooks.
    source = raw.replace(b"\\\r\n", b"").replace(b"\\\n", b"")
    parent = PurePosixPath(path).parent
    for argument in INCLUDE.findall(source):
        local, system = QUOTED.match(argument), ANGLED.match(argument)
        need(local is not None or system is not None,
             "Computed includes are not safe for this static preview.", "MR_OPTIMIZE_PRUNE_DEPENDENCY")
        try:
            name = (local or system)[1].decode("ascii")
            path_parts(name)
        except UnicodeError:
            fail("MR_OPTIMIZE_PRUNE_DEPENDENCY", "Include path is not portable.")
        candidates = {str(parent / name), name} & index.keys()
        if local:
            need(bool(candidates), "A quoted include has no pinned input.", "MR_OPTIMIZE_PRUNE_DEPENDENCY")
        for target in candidates:
            dependencies.add(target)


def scene_edges(fd, path, index, files, graph):
    from scene_dependencies import Audit

    class PinnedAudit(Audit):
        def read(self, member, kind):
            if member not in index:
                raise InventoryError("MR_DEP_UNPINNED", "Scene reference has no declared input.")
            return super().read(member, kind)

    audit = PinnedAudit(fd, MAX_FILES, 4096, MAX_TOTAL)
    audit.visit(path, "scene", path, ())
    need(not audit.errors and not audit.limit_hit, "Scene references could not be audited completely.",
         "MR_OPTIMIZE_PRUNE_DEPENDENCY")
    need(set(audit.nodes) <= index.keys(), "Audited scene closure contains an input without a SHA pin.",
         "MR_OPTIMIZE_PRUNE_DEPENDENCY")
    for name, (metadata, _) in audit.nodes.items():
        need(metadata["sha256"] == sha256(files[name]).hexdigest(), "Audited scene input changed.",
             "MR_OPTIMIZE_PRUNE_PIN")
    for edge in audit.edges:
        graph[edge["source"]].add(edge["target"])


def archive(paths, files, modes):
    buffer = io.BytesIO()
    with tarfile.open(mode="w", fileobj=buffer, format=tarfile.USTAR_FORMAT) as tar:
        for path in sorted(paths):
            info = tarfile.TarInfo(path)
            info.mode = modes[path]
            info.size = len(files[path])
            tar.addfile(info, io.BytesIO(files[path]))
    raw = buffer.getvalue()
    packed = gzip.compress(raw, compresslevel=9, mtime=0)
    return packed, {"files": len(paths), "payload_bytes": sum(len(files[k]) for k in paths),
                    "tar_bytes": len(raw), "bytes": len(packed), "sha256": sha256(packed).hexdigest()}


def run(root, spec):
    index, roots, scene_roots, output = manifest(spec)
    try:
        with project_root(root) as fd:
            files, modes = payloads(fd, index)
            graph = {p: set(row["deps"]) for p, row in index.items()}
            for path in scene_roots:
                scene_edges(fd, path, index, files, graph)
            kept = set()
            pending = deque([*roots, *scene_roots])
            while pending:
                item = pending.popleft()
                if item not in kept:
                    kept.add(item)
                    if index[item]["kind"] == "code":
                        add_includes(item, files[item], index, graph[item])
                    pending.extend(sorted(graph[item] - kept))
            _, before = archive(index, files, modes)
            packed, after = archive(kept, files, modes)
            if output is not None:
                parts = path_parts(output)
                try:
                    with descend(fd, parts[:-1]) as folder:
                        os.mkdir(parts[-1], mode=0o700, dir_fd=folder)
                        with descend(folder, parts[-1:]) as staging:
                            write_new(staging, "reachable.tar.gz", packed, mode=0o600)
                except OSError:
                    fail("MR_OPTIMIZE_PRUNE_OUTPUT", "Staging requires a new path in an existing local directory.")
    except InventoryError:
        fail("MR_OPTIMIZE_PRUNE_PATH", "Cannot open the project without following links.")
    return {"schema": "mossrail.optimize-prune-report/v1", "before": before, "after": after,
            "savings": {k: before[k]-after[k] for k in ("files", "payload_bytes", "tar_bytes", "bytes")},
            "kept": sorted(kept),
            "excluded": [{"path": p, "kind": index[p]["kind"], "bytes": len(files[p]),
                          "reason": "not-reachable-in-reviewed-graph"} for p in sorted(index.keys()-kept)],
            "resolved_dependencies": {p: sorted(graph[p]) for p in sorted(graph)},
            "scope": "file-level declared graph plus literal C/C++ includes and optional native scene audit",
            "limitations": ["Dynamic references and non-include build/link edges must be declared.",
                            "Opaque build artifacts are copied verbatim, not rewritten or stripped.",
                            "No source file is deleted."],
            "staged": f"{output}/reachable.tar.gz" if output is not None else None}
