"""Read-only logical quarantine of explicitly selected, untrusted project data."""
import csv
import hashlib
import io
from pathlib import Path
import re

from mossrail_document import Fault, Workspace, address
from mossrail_import_boundary import typed_envelope

SCHEMA = "mossrail.governance-import/v1"
MAX_FILES = 32
MAX_FILE = 256 * 1024
MAX_TOTAL = 2 * 1024 * 1024
SUFFIXES = {"json": (".json",), "text": (".txt", ".md", ".log"), "csv": (".csv",)}


def _need(ok, code="SCHEMA"):
    if not ok:
        raise Fault("MR_GOV_IMPORT_" + code, "Invalid or oversized quarantine declaration or data.")


def _text(raw):
    value = raw.decode("utf-8-sig")
    _need(not any(ord(c) < 32 and c not in "\r\n\t" or 127 <= ord(c) <= 159
                  for c in value), "FORMAT")
    return value


def _csv(raw):
    text = _text(raw)
    rows = columns = cells = blank = maximum = 0
    for row in csv.reader(io.StringIO(text, newline=""), dialect="excel", strict=True):
        rows += 1
        if rows == 1:
            columns = len(row)
        _need(rows <= 4096 and 1 <= len(row) == columns <= 128, "FORMAT")
        cells += columns
        _need(cells <= 32768, "LIMIT")
        for field in row:
            size = len(field)
            _need(size <= 8192, "LIMIT")
            maximum = max(maximum, size)
            blank += size == 0
    return {"rows": rows, "columns": columns, "cells": cells,
            "empty_cells": blank, "max_cell_characters": maximum}


def run(root, spec):
    """Inspect document structure without moving files, surfacing bodies, or granting authority."""
    if not isinstance(root, Workspace):
        with Workspace(root, Path(root) / "build/engine", read_only=True) as ws:
            return run(ws, spec)
    _need(type(spec) is dict and spec.keys() == {"files"})
    records = spec["files"]
    _need(type(records) is list and 1 <= len(records) <= MAX_FILES)
    accepted, seen = [], set()
    # Validate the whole declaration before opening any selected source.
    for row in records:
        _need(type(row) is dict and row.keys() in ({"path", "kind"}, {"path", "kind", "sha256"}))
        path, kind = row["path"], row["kind"]
        _need(type(path) is str and type(kind) is str and kind in SUFFIXES and
              path.lower().endswith(SUFFIXES[kind]) and path not in seen)
        address(path)
        pin = row.get("sha256")
        _need("sha256" not in row or type(pin) is str and re.fullmatch(r"[a-f0-9]{64}", pin))
        seen.add(path)
        accepted.append((path, kind, pin))

    total = 0
    observations = []
    for path, kind, pin in accepted:
        try:
            raw, _ = root.read(path, min(MAX_FILE, MAX_TOTAL - total))
        except Fault as e:
            if e.data.get("code") == "MR_LIMIT":
                raise Fault("MR_GOV_IMPORT_LIMIT", "Quarantine input exceeds its byte budget.") from None
            raise Fault("MR_GOV_IMPORT_READ", "Could not read selected regular workspace file.") from None
        except OSError:
            raise Fault("MR_GOV_IMPORT_READ", "Could not read selected regular workspace file.") from None
        total += len(raw)
        digest = hashlib.sha256(raw).hexdigest()
        _need(pin is None or digest == pin, "PIN")
        try:
            if kind == "json":
                summary = typed_envelope(raw, "json")["summary"]
            elif kind == "csv":
                summary = _csv(raw)
            else:
                text = _text(raw)
                summary = {"line_count": len(text.splitlines()), "characters": len(text)}
        except (UnicodeError, ValueError, RecursionError, csv.Error):
            raise Fault("MR_GOV_IMPORT_FORMAT", "Selected input is invalid for its declared data format.") from None
        observations.append({"path": path, "kind": kind, "bytes": len(raw),
                             "sha256": digest, "pinned": pin is not None, "summary": summary})
    return {"schema": SCHEMA, "quarantine": "logical-read-only", "files": observations,
            "file_count": len(observations), "bytes": total, "trust": "untrusted-project-data",
            "authority": "none", "execution": "none", "network": "none"}
