"""Real local tool adapters for the specialized editor workflow catalog."""
import csv
from hashlib import sha256
import io
import re

from mossrail_document import decode, encode, fail

LOCALE = "fixtures/localization-portable/catalog.json"
SCENE = "demos/studio/trinca-piloto.scene.json"
TABLE = "fixtures/balance-lab/baseline.json"
FIELD = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")


def need(ok, message, code="MR_SPECIALIZED_OPS"):
    if not ok:
        fail(code, message)


def inspect_localization(w, path=LOCALE):
    from mossrail_localization_exchange import HEADER, MAX_BYTES, export_csv, import_csv

    raw, _ = w.read(path, MAX_BYTES)
    doc = decode(raw)
    exported = export_csv(doc)
    restored = import_csv(exported, doc["fallback"])
    need(restored == doc, "Localization CSV round trip changed the source.", "MR_SPECIALIZED_LOCALIZATION")
    readers = list(csv.DictReader(io.StringIO(exported.decode("utf-8"), newline="")))
    fallback = doc["locales"][next(k for k in doc["locales"] if k.casefold() == doc["fallback"].casefold())]
    return {"schema": "mossrail.specialized-localization/v1", "path": path,
            "source_sha256": sha256(raw).hexdigest(), "fallback": doc["fallback"],
            "locales": [{"id": name, "keys": len(entries),
                         "missing_fallback_keys": sorted(fallback.keys() - entries.keys())}
                        for name, entries in sorted(doc["locales"].items())],
            "columns": list(HEADER), "rows": readers[:128], "row_count": len(readers),
            "rows_truncated": len(readers) > 128, "csv_sha256": sha256(exported).hexdigest(),
            "roundtrip_equal": True}


def inspect_asset_dependencies(w, path=SCENE):
    from asset_inventory import InventoryError
    from scene_dependencies import Audit, VERSION, ref_path

    audit = Audit(None, 256, 1024, 32 * 1024 * 1024)
    try:
        ref_path(path)
        audit.root = w.root
        audit.visit(path, "scene", path, ())
    except InventoryError as exc:
        audit.error(exc.code, path, (), str(exc))
    nodes = [dict(audit.nodes[p][0], kind=next(iter(audit.kinds[p]))) for p in sorted(audit.nodes)]
    return {"schema": VERSION, "ok": not audit.errors, "scene": path,
            "summary": {"nodes": len(nodes), "edges": len(audit.edges), "input_bytes": audit.bytes,
                        "errors": len(audit.errors), "truncated": audit.limit_hit},
            "errors": audit.errors, "nodes": nodes,
            "edges": sorted(audit.edges, key=lambda e: (e["source"], e["pointer"], e["target"]))}


def inspect_data_table(w, path=TABLE, table="strategies", edit=None, expected_revision=None):
    from mossrail_asset_data import build

    raw, _ = w.read(path, 128 * 1024)
    need(path.endswith(".json"), "Expected a bounded local JSON table source.")
    data, _ = build(raw, "json", {})
    doc = decode(data["json"])
    need(type(table) is str and FIELD.fullmatch(table) and type(doc) is dict
         and type(doc.get(table)) is list and 1 <= len(doc[table]) <= 128
         and all(type(row) is dict for row in doc[table]), "Expected a nonempty declared record table.")
    rows = doc[table]
    columns = sorted(rows[0])
    ids = [row.get("id") for row in rows]
    scalars = (int, float, str, bool, type(None))
    need(1 <= len(columns) <= 32 and "id" in columns and all(FIELD.fullmatch(k) for k in columns)
         and all(type(k) is str and FIELD.fullmatch(k) for k in ids) and len(set(ids)) == len(ids)
         and all(sorted(row) == columns and all(type(v) in scalars for v in row.values()) for row in rows),
         "Rows need distinct IDs and a homogeneous bounded scalar layout.")
    revision = sha256(raw).hexdigest()
    need(expected_revision is None or expected_revision == revision,
         "Data-table revision is stale.", "MR_SPECIALIZED_TABLE_CONFLICT")
    preview = None
    if edit is not None:
        need(expected_revision == revision and type(edit) is dict and edit.keys() == {"id", "column", "value"}
             and type(edit["id"]) is str and edit["id"] in ids and type(edit["column"]) is str
             and edit["column"] in columns and edit["column"] != "id", "Expected a pinned editable scalar cell.")
        row = rows[ids.index(edit["id"])]
        column = edit["column"]
        value = edit["value"]
        before = row[column]
        need(type(value) is type(before) and (type(value) is not str or len(value.encode("utf-8")) <= 512),
             "Preview value must preserve the cell type.")
        row[column] = value
        encoded = encode(doc)
        normalized, _ = build(encoded, "json", {})
        preview = {"id": edit["id"], "column": column, "before": before, "after": value,
                   "candidate_sha256": sha256(normalized["json"]).hexdigest()}
    return {"schema": "mossrail.specialized-data-table/v1", "path": path, "table": table,
            "source_sha256": revision, "columns": columns, "rows": rows, "preview": preview}


def inspect_build_package(w, file=None, public_key=None):
    from mossrail_build_package import MAX_ARCHIVE, verify
    from mossrail_build_profiles import plan

    need((file is None) == (public_key is None), "Select both a package and its public key.")
    if file is None:
        return {"schema": "mossrail.specialized-build-package/v1",
                "plan": plan("release", target="engine"), "verification": None}
    blob, _ = w.read(file, MAX_ARCHIVE)
    key, _ = w.read(public_key, 4096)
    return {"schema": "mossrail.specialized-build-package/v1", "plan": None,
            "verification": {"package_sha256": sha256(blob).hexdigest(), "manifest": verify(blob, key)}}


TOOLS = {
    "build-package": {"title": "Build / Package Manager", "handler": inspect_build_package,
                      "sample": {"file": None, "public_key": None},
                      "types": {"file": "file-or-null", "public_key": "file-or-null"}},
    "localization": {"title": "Localization Editor", "handler": inspect_localization, "sample": {"path": LOCALE}},
    "data-table": {"title": "Data Table Editor", "handler": inspect_data_table,
                   "sample": {"path": TABLE, "table": "strategies", "edit": None, "expected_revision": None},
                   "types": {"table": "label", "edit": "json", "expected_revision": "sha256-or-null"}},
    "asset-dependencies": {"title": "Asset Dependency Viewer", "handler": inspect_asset_dependencies,
                           "sample": {"path": SCENE}},
}
