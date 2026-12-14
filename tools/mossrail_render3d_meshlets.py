"""Lossless bounded meshlets and selection of authored maquette LOD groups."""

from collections import defaultdict
import heapq
from math import hypot, inf, nextafter

from mossrail_document import fail

MAX_VERTICES = 36_000
MAX_TRIANGLES = 12_000


def need(ok, message):
    if not ok:
        fail("MR_RENDER3D_MESHLETS", message)


def num(v, a=-1e8, b=1e8):
    return type(v) in (int, float) and a <= v <= b


def integer(v, a, b):
    return type(v) is int and a <= v <= b


def coordinates(vertices):
    need(type(vertices) in (list, tuple) and 3 <= len(vertices) <= MAX_VERTICES and
         all(type(p) in (list, tuple) and len(p) == 3 and all(num(v) for v in p) for p in vertices),
         "Expected a finite bounded array of 3D vertices.")


def indices(faces, size, limit=MAX_TRIANGLES):
    need(type(faces) in (tuple, list) and 1 <= len(faces) <= limit and
         all(type(f) in (tuple, list) and len(f) == 3 and all(integer(i, 0, size - 1) for i in f)
             and len(set(f)) == 3 for f in faces), "Invalid triangle index list.")


def bounds(vertices, used):
    rows = [vertices[i] for i in used]
    return [[min(p[k] for p in rows) for k in range(3)], [max(p[k] for p in rows) for k in range(3)]]


def partition(vertices, triangles, max_vertices=64, max_triangles=126):
    """Use shared indexed edges and preserve each triangle's winding and source ID."""
    coordinates(vertices)
    indices(triangles, len(vertices))
    need(integer(max_vertices, 3, 64) and integer(max_triangles, 1, 126), "Invalid meshlet quotas.")
    edges, neighbours = {}, defaultdict(list)
    for i, (a, b, c) in enumerate(triangles):
        for u, v in ((a,b), (b,c), (c,a)):
            key = (min(u,v), max(u,v))
            if key in edges:
                j = edges[key]
                neighbours[i].append(j)
                neighbours[j].append(i)
            # Consecutive incidences retain connectivity even for non-manifold edges,
            # without building a quadratic clique for a pathological fan.
            edges[key] = i
    used = bytearray(len(triangles))
    out = []
    for start in range(len(triangles)):
        if used[start]:
            continue
        local, faces, ids = {}, [], []
        queue, queued = [start], {start}
        while queue and len(faces) < max_triangles:
            i = heapq.heappop(queue)
            face = triangles[i]
            if used[i] or len(local) + sum(j not in local for j in face) > max_vertices:
                continue
            used[i] = 1
            ids.append(i)
            faces.append([local.setdefault(j, len(local)) for j in face])
            for n in neighbours[i]:
                if not used[n] and n not in queued:
                    heapq.heappush(queue, n)
                    queued.add(n)
        source = list(local)
        lo, hi = bounds(vertices, source)
        center = [(a+b)/2 for a,b in zip(lo,hi)]
        radius = nextafter(max(hypot(*(v-c for v,c in zip(vertices[i], center))) for i in source), inf)
        out.append({"vertex_indices": source, "triangles": faces, "source_triangles": ids,
                    "center": center, "radius": radius})
    return out


def flatten(vertices, meshlets, *, complete=True, expected_triangles=None):
    """Expand renderer input in source triangle order, retaining exact position payloads."""
    coordinates(vertices)
    need(type(complete) is bool and type(meshlets) in (list, tuple) and len(meshlets) <= MAX_TRIANGLES and
         (bool(meshlets) or not complete), "Invalid meshlet list.")
    need(expected_triangles is None or integer(expected_triangles, 1, MAX_TRIANGLES),
         "Invalid expected source triangle count.")
    faces = {}
    for m in meshlets:
        need(type(m) is dict and m.keys() == {"vertex_indices", "triangles", "source_triangles", "center", "radius"},
             "Invalid meshlet fields.")
        source, local, ids = m["vertex_indices"], m["triangles"], m["source_triangles"]
        need(type(source) in (list, tuple) and 3 <= len(source) <= 64 and
             all(integer(j, 0, len(vertices)-1) for j in source) and len(set(source)) == len(source),
             "Invalid meshlet vertex remap.")
        indices(local, len(source), 126)
        need(type(ids) in (list, tuple) and len(ids) == len(local), "Expected one source ID per local triangle.")
        for id_, f in zip(ids, local):
            bound = MAX_TRIANGLES if expected_triangles is None else expected_triangles
            need(integer(id_, 0, bound-1) and id_ not in faces, "Duplicate or invalid source triangle ID.")
            faces[id_] = [list(vertices[source[j]]) for j in f]
    total = len(faces) if expected_triangles is None else expected_triangles
    need(not complete or set(faces) == set(range(total)), "Complete meshlet set has missing source IDs.")
    return [vertex for id_ in sorted(faces) for vertex in faces[id_]]


def select(levels, distance):
    """Return the authored tier for a finite camera distance, including exact boundaries."""
    need(num(distance, 0) and type(levels) is list and 1 <= len(levels) <= 8, "Invalid LOD tiers or distance.")
    active = 0
    previous = -1
    for i, row in enumerate(levels):
        need(type(row) is dict and row.keys() == {"min_distance", "parts"}, "Invalid LOD tier fields.")
        threshold, parts = row["min_distance"], row["parts"]
        need(num(threshold, 0) and (threshold == 0 if i == 0 else threshold > previous) and
             type(parts) is list and 1 <= len(parts) <= 64 and all(integer(k, 0, 63) for k in parts) and
             len(set(parts)) == len(parts), "LOD tiers must begin at zero and use strictly increasing distances and distinct part IDs.")
        previous = threshold
        if threshold <= distance:
            active = i
    return {"level": active, "min_distance": levels[active]["min_distance"], "parts": list(levels[active]["parts"])}


def select_meshes(maquette, levels, distance, *, extent_tolerance=0):
    """Select preauthored expanded/merged groups; validate used AABBs and triangle budget."""
    chosen = select(levels, distance)
    need(type(maquette) is dict and type(maquette.get("version")) is int and maquette["version"] == 1
         and type(maquette.get("meshes")) is list and 1 <= len(maquette["meshes"]) <= 64
         and num(extent_tolerance, 0, 1e4), "Invalid maquette or LOD extent tolerance.")
    meshes = maquette["meshes"]
    materials = maquette.get("materials")
    need(type(materials) is dict and bool(materials), "Expected maquette materials for LOD groups.")
    parts = {}
    detail = None
    old_cost = MAX_TRIANGLES
    for row in levels:
        envelopes = []
        cost = 0
        for i in row["parts"]:
            need(i < len(meshes), "LOD references an absent maquette mesh.")
            if i not in parts:
                mesh = meshes[i]
                need(type(mesh) is dict and {"vertices", "triangles", "material"} <= mesh.keys() and
                     type(mesh["material"]) is str and mesh["material"] in materials, "Invalid maquette mesh.")
                vertices, triangles = mesh["vertices"], mesh["triangles"]
                coordinates(vertices)
                indices(triangles, len(vertices))
                parts[i] = (bounds(vertices, {j for face in triangles for j in face}), len(triangles))
            box, total = parts[i]
            envelopes.append(box)
            cost += total
        box = [[fn(a[end][k] for a in envelopes) for k in range(3)] for end, fn in enumerate((min,max))]
        if detail is None:
            detail = box
        need(all(abs(x-y) <= extent_tolerance for a,b in zip(box,detail) for x,y in zip(a,b)),
             "An LOD proxy exceeds the authored group's extent tolerance.")
        need(cost <= old_cost, "A farther LOD uses more triangles than its preceding group.")
        old_cost = cost
        if row is levels[chosen["level"]]:
            chosen.update(bounds=box, triangle_count=cost)
    return chosen
