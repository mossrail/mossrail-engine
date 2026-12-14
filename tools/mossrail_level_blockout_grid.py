"""Assemble a technical walkable/solid grid from reusable blockout modules."""
import re

from mossrail_document import Fault

SCHEMA = "MR_BLOCKOUT_SCHEMA"
GEOMETRY = "MR_BLOCKOUT_GEOMETRY"
MAX_SIDE = 128
MAX_CELLS = 16_384
MAX_MODULES = 128
MAX_MODULE_CELLS = 65_536
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
CELLS = frozenset(".#")


def need(condition, message, code=SCHEMA):
    if not condition:
        raise Fault(code, message)


def fields(value, expected):
    return type(value) is dict and value.keys() == expected


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def identifier(value):
    return type(value) is str and ID.fullmatch(value) is not None


def assemble(raw):
    """Return a deterministic blockout without modifying the caller's plan.

    Module footprints include walls as well as floors. Uncovered cells are
    solid; touching footprints are legal, but shared cells are not.
    """
    need(fields(raw, {"width", "height", "tile_px", "modules", "placements"}),
         "Expected exact blockout grid fields.")
    width, height, tile_px = (raw[key] for key in ("width", "height", "tile_px"))
    need(integer(width, 1, MAX_SIDE) and integer(height, 1, MAX_SIDE)
         and width * height <= MAX_CELLS and integer(tile_px, 4, 64),
         "Blockout grid dimensions or tile size exceed the supported limits.")
    definitions, plan = raw["modules"], raw["placements"]
    need(type(definitions) is list and 1 <= len(definitions) <= MAX_MODULES
         and type(plan) is list and 1 <= len(plan) <= width * height,
         "Expected a bounded list of modules and placements.")

    modules, module_cells = {}, 0
    for definition in definitions:
        need(fields(definition, {"id", "rows"}) and identifier(definition["id"]),
             "Invalid blockout module fields or identifier.")
        name, rows = definition["id"], definition["rows"]
        need(name not in modules, "Duplicate blockout module identifier.")
        need(type(rows) is list and 1 <= len(rows) <= MAX_SIDE and type(rows[0]) is str
             and 1 <= len(rows[0]) <= MAX_SIDE,
             "Invalid blockout module dimensions.")
        w = len(rows[0])
        module_cells += w * len(rows)
        need(module_cells <= MAX_MODULE_CELLS, "Blockout module cells exceed the catalog limit.")
        need(all(type(row) is str and len(row) == w and all(cell in CELLS for cell in row)
                 for row in rows), "Blockout modules require rectangular rows of '.' or '#'.")
        modules[name] = rows

    output = [list("#" * width) for _ in range(height)]
    occupied = bytearray(width * height)
    placements = []
    for placement in plan:
        need(fields(placement, {"module", "x", "y"}) and identifier(placement["module"])
             and type(placement["x"]) is int and type(placement["y"]) is int,
             "Invalid blockout placement fields or coordinates.")
        name, x, y = placement["module"], placement["x"], placement["y"]
        need(name in modules, "Blockout placement references an undefined module.", GEOMETRY)
        rows = modules[name]
        h, w = len(rows), len(rows[0])
        need(0 <= x <= width - w and 0 <= y <= height - h,
             "Blockout module footprint exceeds the grid.", GEOMETRY)
        for offset, row in enumerate(rows, y):
            start = offset * width + x
            need(not any(occupied[start:start+w]), "Blockout module footprints overlap.", GEOMETRY)
            occupied[start:start+w] = b"\x01" * w
            output[offset][x:x+w] = row
        placements.append({"module": name, "x": x, "y": y})

    rows = ["".join(row) for row in output]
    walkable_cells = sum(row.count(".") for row in rows)
    need(walkable_cells > 0, "Blockout must have at least one walkable cell.", GEOMETRY)
    return {"width": width, "height": height, "tile_px": tile_px, "rows": rows,
            "placements": placements, "walkable_cells": walkable_cells,
            "uncovered_cells": width * height - sum(occupied)}
