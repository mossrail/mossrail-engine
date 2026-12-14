#!/usr/bin/env python3
"""Author bounded heightfields and emit a native-visible Mossrail maquette mesh."""
import argparse
import hashlib
import json
import math
import re
import sys

from asset_inventory import InventoryError, descend, project_root, relparts
from mossrail_art_check import plain_json, read
from mossrail_document import write_new

SCHEMA = "mossrail.terrain3d/v1"
MAX_INPUT = 64 * 1024
MAX_VERTICES, MAX_TRIANGLES = 256, 384
MAX_HEIGHT = 128
RGB = re.compile(r"#[0-9a-fA-F]{6}\Z")


def check(ok, code, message):
    if not ok:
        raise InventoryError(code, message)


def actual(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi and math.isfinite(value)


def geometry(w, h):
    check(type(w) is int and type(h) is int and 2 <= w <= 128 and 2 <= h <= 128,
          "MR_TERRAIN3D_SIZE", "Expected 2–128 columns and rows of height samples.")
    vertices = w*h
    faces = 2*(w-1)*(h-1)
    check(vertices <= MAX_VERTICES and faces <= MAX_TRIANGLES, "MR_TERRAIN3D_BUDGET",
          "Native maquette budget: at most 256 vertices and 384 triangles.")
    return vertices, faces


def clean(raw):
    check(isinstance(raw, dict) and raw.keys() == {"version", "step", "heights", "material"}
          and type(raw["version"]) is int and raw["version"] == 1,
          "MR_TERRAIN3D_FORMAT", "Expected heightfield version 1, step, heights and material.")
    step, rows, material = raw["step"], raw["heights"], raw["material"]
    check(isinstance(step, list) and len(step) == 2 and all(actual(n, .0625, 128) for n in step),
          "MR_TERRAIN3D_STEP", "Expected [X,Z] sample spacing, each between 0.0625 and 128.")
    check(isinstance(rows, list) and len(rows) >= 2 and isinstance(rows[0], list),
          "MR_TERRAIN3D_SIZE", "Field requires a rectangular grid of height samples.")
    w, h = len(rows[0]), len(rows)
    geometry(w, h)
    check(all(isinstance(row, list) and len(row) == w and
              all(actual(v, -MAX_HEIGHT, MAX_HEIGHT) for v in row) for row in rows),
          "MR_TERRAIN3D_HEIGHT", "Use rectangular, finite elevations between −128 and 128.")
    check(isinstance(material, list) and len(material) == 3 and
          all(isinstance(c, str) and RGB.fullmatch(c) for c in material),
          "MR_TERRAIN3D_MATERIAL", "A material is three opaque #RRGGBB shades.")
    return {"version": 1, "step": list(step), "heights": [list(r) for r in rows],
            "material": [c.lower() for c in material]}


def create(cols, rows, sx=1, sz=1, height=0, material=("#2b4d46", "#597b62", "#a7be82")):
    geometry(cols, rows)
    return clean({"version": 1, "step": [sx, sz], "heights": [[height]*cols for _ in range(rows)],
                  "material": list(material)})


def sculpt(raw, x, z, radius, mode, value):
    doc = clean(raw)
    rows = doc["heights"]
    w, h = len(rows[0]), len(rows)
    check(type(x) is int and type(z) is int and 0 <= x < w and 0 <= z < h,
          "MR_TERRAIN3D_SAMPLE", "Sculpt center outside sample grid.")
    check(type(radius) is int and 0 <= radius <= 128 and mode in ("set", "add") and
          actual(value, -MAX_HEIGHT, MAX_HEIGHT),
          "MR_TERRAIN3D_BRUSH", "Expected radius 0–128, mode set/add and value −128..128.")
    changed = 0
    for j, row in enumerate(rows):
        for i, current in enumerate(row):
            if (i-x)**2 + (j-z)**2 <= radius*radius:
                nxt = value if mode == "set" else current+value
                check(actual(nxt, -MAX_HEIGHT, MAX_HEIGHT), "MR_TERRAIN3D_HEIGHT",
                      "Brush would exceed the −128..128 height limit. Nothing saved.")
                if nxt != current:
                    row[i] = nxt
                    changed += 1
    return doc, changed


def bounds(doc):
    step_x, step_z = doc["step"]
    heights = doc["heights"]
    return {"min": [0, min(map(min, heights)), 0],
            "max": [(len(heights[0])-1)*step_x, max(map(max, heights)), (len(heights)-1)*step_z]}


def sample(raw, x, z):
    doc = clean(raw)
    src = bounds(doc)
    check(actual(x, 0, src["max"][0]) and actual(z, 0, src["max"][2]),
          "MR_TERRAIN3D_SAMPLE", "World coordinate outside terrain.")
    sx, sz = doc["step"]
    rows = doc["heights"]
    ux, vz = x/sx, z/sz
    cx, cz = min(int(ux), len(rows[0])-2), min(int(vz), len(rows)-2)
    u, v = min(1, max(0, ux-cx)), min(1, max(0, vz-cz))
    a, b, c, d = rows[cz][cx], rows[cz][cx+1], rows[cz+1][cx+1], rows[cz+1][cx]
    y = (1-u)*a+(u-v)*b+v*c if u >= v else (1-v)*a+(v-u)*d+u*c
    return {"at": [x, y, z], "cell": [cx, cz], "triangle": "abc" if u >= v else "adc"}


def materialize(raw):
    doc = clean(raw)
    rows, (sx, sz) = doc["heights"], doc["step"]
    w, h = len(rows[0]), len(rows)
    vertex_count, triangle_count = geometry(w, h)
    span = bounds(doc)
    mid = [(a+b)/2 for a, b in zip(span["min"], span["max"])]
    scale = 4/max(b-a for a, b in zip(span["min"], span["max"]))
    vertices = []
    for z, row in enumerate(rows):
        for x, y in enumerate(row):
            vertices.append([round((value-center)*scale, 10)
                             for value, center in zip((x*sx, y, z*sz), mid)])
    triangles = []
    for z in range(h-1):
        for x in range(w-1):
            a = z*w+x
            b, c, d = a+1, a+w+1, a+w
            triangles.extend(([a, d, c], [a, c, b]))
    maquette = {
        "version": 1, "size": [128, 128], "pixels_per_unit": 18,
        "light": [1.15, 1, 1.4], "materials": {"terrain": doc["material"]},
        "meshes": [{"vertices": vertices, "triangles": triangles, "material": "terrain"}],
        "views": [{"id": "obliqua", "yaw": 36, "pitch": 40},
                  {"id": "cume", "yaw": 0, "pitch": 85}],
    }
    return maquette, {"grid": [w, h], "vertices": vertex_count, "triangles": triangle_count,
                      "source_bounds": span, "normalization": {"center": mid, "scale": scale}}


def serialize(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                       separators=(",", ":"))+"\n").encode("utf-8")


def put(fd, output, value):
    path = relparts(output)
    check(path[-1].lower().endswith(".json"), "MR_TERRAIN3D_OUTPUT", "Expected a .json output path.")
    raw = serialize(value)
    try:
        with descend(fd, path[:-1]) as parent:
            write_new(parent, path[-1], raw, mode=0o644)
    except FileExistsError as exc:
        raise InventoryError("MR_TERRAIN3D_EXISTS", "Output already exists.", output) from exc
    except OSError as exc:
        raise InventoryError("MR_TERRAIN3D_OUTPUT", "Cannot publish new JSON output.", output) from exc
    return {"path": output, "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}


def run(args):
    with project_root(args.root) as fd:
        if args.command == "init":
            artifact = create(args.cols, args.rows, args.step_x, args.step_z, args.height)
            return {"grid": [args.cols, args.rows], "output": put(fd, args.out, artifact)}
        raw = read(fd, args.source, MAX_INPUT)
        doc = clean(plain_json(raw))
        source = {"path": args.source, "sha256": hashlib.sha256(raw).hexdigest()}
        if args.command == "sample":
            return {"source": source, "sample": sample(doc, args.x, args.z)}
        if args.command == "sculpt":
            sculpted, changed = sculpt(doc, args.x, args.z, args.radius, args.mode, args.value)
            return {"source": source, "changed_samples": changed, "output": put(fd, args.out, sculpted)}
        artifact, stats = materialize(doc)
        return {"source": source, **stats, "output": put(fd, args.out, artifact)}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", required=True, help="Real local project directory.")
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="Create a flat heightfield.")
    init.add_argument("--cols", type=int, required=True)
    init.add_argument("--rows", type=int, required=True)
    init.add_argument("--step-x", type=float, default=1)
    init.add_argument("--step-z", type=float, default=1)
    init.add_argument("--height", type=float, default=0)
    s = sub.add_parser("sculpt", help="Set/add heights inside a grid-sample circle.")
    for dim in ("x", "z"):
        s.add_argument("--"+dim, required=True, type=int)
    s.add_argument("--radius", type=int, default=0)
    s.add_argument("--mode", choices=("set", "add"), required=True)
    s.add_argument("--value", type=float, required=True)
    export = sub.add_parser("export", help="Materialize a native maquette JSON.")
    sampling = sub.add_parser("sample", help="Query piecewise triangular height at a world coordinate.")
    for dim in ("x", "z"):
        sampling.add_argument("--"+dim, required=True, type=float)
    for subparser in (s, export, sampling):
        subparser.add_argument("--source", required=True)
    for subparser in (s, export, init):
        subparser.add_argument("--out", required=True)
    args = p.parse_args(argv)
    try:
        result = {"schema": SCHEMA, "ok": True, **run(args)}
    except InventoryError as exc:
        result = {"schema": SCHEMA, "ok": False, "diagnostics": [
            {"code": exc.code, "message": str(exc), "path": exc.path}]}
    print(json.dumps(result, ensure_ascii=True, sort_keys=True, allow_nan=False))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
