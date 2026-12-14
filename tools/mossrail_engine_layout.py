#!/usr/bin/env python3
"""Locate canonical Mossrail module entry points without scanning a project or running them."""
import argparse
import json
import os
from pathlib import Path
import re
import sys

from asset_inventory import InventoryError, descend, file_fd, project_root
from scene_dependencies import ref_path, strict_json

SCHEMA = "mossrail.engine-layout/v1"
INDEX = "engine.layout.json"
NAMESPACE = re.compile(r"[a-z][a-z0-9_-]{0,63}")
MAX_METADATA = 128 * 1024


class LayoutError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def expect(condition, code, message):
    if not condition:
        raise LayoutError(code, message)


def lookup(fd, filename, *, metadata=False):
    try:
        *parent, name = ref_path(filename)
        with descend(fd, parent) as directory:
            with file_fd(directory, name) as (file, info):
                expect(info.st_size > 0, "MR_LAYOUT_REFERENCE", "Referenced file is empty.")
                if metadata:
                    expect(info.st_size <= MAX_METADATA, "MR_LAYOUT_LIMIT", "Metadata is too large.")
                    with os.fdopen(os.dup(file), "rb") as source:
                        return strict_json(source.read(MAX_METADATA + 1))
    except (OSError, InventoryError) as exc:
        raise LayoutError("MR_LAYOUT_REFERENCE", "Missing or unsafe layout reference.") from exc


def row(root, data):
    expect(isinstance(data, dict) and {"namespace", "paths"} <= data.keys() <=
           {"namespace", "paths", "descriptor"}, "MR_LAYOUT_SCHEMA", "Invalid module entry.")
    name, paths = data["namespace"], data["paths"]
    expect(isinstance(name, str) and NAMESPACE.fullmatch(name) and isinstance(paths, list)
           and 1 <= len(paths) <= 64 and all(isinstance(p, str) for p in paths)
           and len(set(paths)) == len(paths), "MR_LAYOUT_SCHEMA", "Invalid namespace or paths.")
    try:
        with descend(root, (name,)):
            pass
    except OSError as exc:
        raise LayoutError("MR_LAYOUT_NAMESPACE", "Module namespace is not a real directory.") from exc
    for path in paths:
        lookup(root, path)
    view = dict(data)
    if "descriptor" in data:
        expect(data["descriptor"] == name + "/module.json", "MR_LAYOUT_SCHEMA",
               "Descriptor must live inside its namespace.")
        detail = lookup(root, data["descriptor"], metadata=True)
        expect(isinstance(detail, dict) and detail.get("namespace") == name and detail.get("paths") == paths
               and detail.get("maturity") in ("stable", "partial", "experimental", "reserved")
               and isinstance(detail.get("limits"), list) and 0 < len(detail["limits"]) <= 32
               and all(isinstance(v, str) and 0 < len(v) <= 1400 for v in detail["limits"])
               and isinstance(detail.get("entrypoints"), list) and 0 < len(detail["entrypoints"]) <= 64,
               "MR_LAYOUT_DRIFT", "Module descriptor differs from its index or lacks an interface.")
        for entry in detail["entrypoints"]:
            expect(isinstance(entry, dict) and entry.get("path") in paths
                   and entry.get("kind") in ("command", "protocol", "browser", "source", "document", "data")
                   and isinstance(entry.get("usage"), str) and 0 < len(entry["usage"]) <= 1400,
                   "MR_LAYOUT_ENTRYPOINT", "Invalid referenced entrypoint.")
        view.update({k: detail[k] for k in ("maturity", "limits", "entrypoints")})
    return view


def inspect(root, selected=None):
    with project_root(root) as fd:
        index = lookup(fd, INDEX, metadata=True)
        expect(isinstance(index, dict) and index.get("schema") == SCHEMA
               and isinstance(index.get("modules"), list) and 1 <= len(index["modules"]) <= 64,
               "MR_LAYOUT_SCHEMA", "Invalid layout index.")
        entries = [row(fd, candidate) for candidate in index["modules"]]
    names = [item["namespace"] for item in entries]
    expect(len(names) == len(set(names)), "MR_LAYOUT_DUPLICATE", "Duplicate namespace.")
    if selected is not None:
        expect(selected in names, "MR_LAYOUT_UNKNOWN", "Unknown namespace.")
        entries = [entry for entry in entries if entry["namespace"] == selected]
    return {"schema": SCHEMA, "module_count": len(names), "selected": selected, "modules": entries}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workspace", default=Path(__file__).resolve().parents[1], type=Path)
    p.add_argument("--namespace")
    a = p.parse_args()
    try:
        print(json.dumps(inspect(a.workspace, a.namespace), ensure_ascii=False, sort_keys=True))
    except (InventoryError, LayoutError, OSError, UnicodeError, ValueError, RecursionError) as exc:
        code = getattr(exc, "code", "MR_LAYOUT_INPUT")
        print(json.dumps({"ok": False, "diagnostic": code}), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
