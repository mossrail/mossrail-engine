"""Inspect bounded OBJ/glTF/GLB structures without resolving external inputs."""
import base64
import math
import re
import struct

from mossrail_asset_data import LIMIT, json_shape, relative
from mossrail_document import Fault, decode


CODE = "MR_ASSET_MODEL"
MAX_ITEMS = 8192
INTEGER = re.compile(r"[+-]?[0-9]{1,9}\Z")
DATA = re.compile(r"data:[A-Za-z0-9./+-]+;base64,([A-Za-z0-9+/]*={0,2})\Z")


def need(ok, message):
    if not ok:
        raise Fault(CODE, message)


def integer(n, lo, hi):
    return type(n) is int and lo <= n <= hi


def ident(i, entries):
    return integer(i, 0, len(entries) - 1)


def uri(value):
    need(type(value) is str, "A model resource needs a declared local URI.")
    if value.startswith("data:"):
        match = DATA.fullmatch(value)
        need(match is not None, "Only bounded base64 data URIs are accepted.")
        base64.b64decode(match.group(1), validate=True)
        return False
    need(relative(value), "Model resource references must be local relative paths.")
    return True


def obj(raw):
    vertices = textures = normals = 0
    faces, lines, points, references = [], 0, 0, []
    for line in raw.decode("utf-8-sig").splitlines():
        tokens = line.split("#", 1)[0].split()
        if not tokens:
            continue
        kind, args = tokens[0], tokens[1:]
        if kind in ("v", "vt", "vn"):
            sizes = {"v": (3, 4), "vt": (1, 2, 3), "vn": (3,)}
            need(len(args) in sizes[kind] and all(len(part) <= 40 and math.isfinite(float(part))
                 and abs(float(part)) <= 1e9 for part in args), "Invalid bounded OBJ vector.")
            vertices += kind == "v"
            textures += kind == "vt"
            normals += kind == "vn"
            need(vertices + textures + normals <= MAX_ITEMS, "OBJ exceeds its vertex record budget.")
        elif kind in ("f", "l", "p"):
            count = {"f": 3, "l": 2, "p": 1}[kind]
            need(count <= len(args) <= 128, "Invalid OBJ geometry reference row.")
            references_row = []
            for corner in args:
                values = corner.split("/")
                need(1 <= len(values) <= (3 if kind == "f" else 2 if kind == "l" else 1)
                     and values[0] and values[-1], "Invalid OBJ corner reference.")
                for axis, value in enumerate(values):
                    if not value and axis == 1 and len(values) == 3:
                        continue
                    need(INTEGER.fullmatch(value) is not None, "Invalid OBJ signed index.")
                    index = int(value)
                    if index < 0:
                        index = (vertices, textures, normals)[axis] + index + 1
                        need(index >= 1, "OBJ relative index is out of range.")
                    need(index > 0, "OBJ indexes cannot be zero.")
                    references_row.append((axis, index))
            faces.append(references_row)
            lines += kind == "l"
            points += kind == "p"
            need(len(faces) <= MAX_ITEMS, "OBJ exceeds its geometry row budget.")
        elif kind == "mtllib":
            need(1 <= len(args) <= 32 and all(relative(value) for value in args),
                 "OBJ material libraries must be local relative files.")
            references.extend(args)
        elif kind not in ("g", "o", "s", "usemtl"):
            raise Fault(CODE, "Unsupported OBJ directive.")
    limits = (vertices, textures, normals)
    need(vertices > 0 and all(index <= limits[axis] for row in faces for axis, index in row),
         "OBJ index refers outside its declared geometry.")
    return {"vertices": vertices, "texcoords": textures, "normals": normals,
            "faces": len(faces) - lines - points, "lines": lines, "point_rows": points,
            "external_references_not_loaded": len(references), "declared_references": sorted(set(references))}


def split_glb(raw):
    need(len(raw) >= 20, "GLB header is incomplete.")
    magic, version, total = struct.unpack_from("<4sII", raw)
    need(magic == b"glTF" and version == 2 and total == len(raw), "Expected a complete GLB version 2.")
    offset = 12
    chunks = []
    while offset < len(raw):
        need(offset + 8 <= len(raw) and len(chunks) < 2, "Unsupported GLB chunk structure.")
        length, kind = struct.unpack_from("<II", raw, offset)
        offset += 8
        need(length % 4 == 0 and offset + length <= len(raw), "Invalid GLB chunk bounds.")
        chunks.append((kind, raw[offset:offset + length]))
        offset += length
    need(chunks and chunks[0][0] == 0x4E4F534A and (len(chunks) == 1 or chunks[1][0] == 0x004E4942),
         "Expected ordered GLB JSON and optional BIN chunks.")
    return chunks[0][1], chunks[1][1] if len(chunks) > 1 else None


def gltf(raw, binary):
    doc = decode(raw)
    json_shape(doc)
    need(type(doc) is dict and type(doc.get("asset")) is dict and doc["asset"].get("version") == "2.0",
         "Expected declared glTF 2.0 model data.")

    def rows(key):
        entries = doc.get(key, [])
        need(type(entries) is list and len(entries) <= MAX_ITEMS and all(type(row) is dict for row in entries),
             "Invalid bounded glTF collection.")
        return entries

    buffers, views, accessors, meshes, nodes, scenes, images, materials = (
        rows(key) for key in ("buffers", "bufferViews", "accessors", "meshes", "nodes", "scenes", "images", "materials"))
    found_binary = False
    references = []
    for index, buffer in enumerate(buffers):
        declared = buffer.get("byteLength")
        need(integer(declared, 1, 2**31 - 1), "Invalid glTF buffer byte length.")
        if "uri" in buffer:
            if uri(buffer["uri"]):
                references.append(buffer["uri"])
        else:
            need(index == 0 and binary is not None and declared <= len(binary) <= declared + 3,
                 "glTF buffer has no valid embedded or declared URI payload.")
            found_binary = True
    need(binary is None or found_binary, "Unreferenced GLB BIN chunk.")
    for row in views:
        parent, offset, extent = row.get("buffer"), row.get("byteOffset", 0), row.get("byteLength")
        need(ident(parent, buffers) and integer(extent, 1, buffers[parent]["byteLength"])
             and integer(offset, 0, buffers[parent]["byteLength"] - extent), "Invalid glTF buffer view bounds.")
    for row in accessors:
        need(row.get("componentType") in (5120, 5121, 5122, 5123, 5125, 5126)
             and type(row.get("componentType")) is int and integer(row.get("count"), 1, 2**31 - 1)
             and row.get("type") in ("SCALAR", "VEC2", "VEC3", "VEC4", "MAT2", "MAT3", "MAT4")
             and ("bufferView" not in row or ident(row["bufferView"], views)), "Invalid glTF accessor declaration.")
    for image in images:
        need(("uri" in image) != ("bufferView" in image), "glTF image source must be unambiguous.")
        if "uri" in image:
            if uri(image["uri"]):
                references.append(image["uri"])
        else:
            need(ident(image["bufferView"], views), "Invalid glTF image buffer view reference.")
    primitives = 0
    for mesh in meshes:
        shapes = mesh.get("primitives")
        need(type(shapes) is list and bool(shapes), "glTF mesh has no declared primitives.")
        for shape in shapes:
            primitives += 1
            need(primitives <= MAX_ITEMS and type(shape) is dict and type(shape.get("attributes")) is dict
                 and bool(shape["attributes"]) and all(ident(index, accessors) for index in shape["attributes"].values())
                 and ("indices" not in shape or ident(shape["indices"], accessors))
                 and ("material" not in shape or ident(shape["material"], materials)),
                 "Invalid glTF mesh primitive references.")
    parents, links = set(), []
    for node in nodes:
        children = node.get("children", [])
        need(type(children) is list and all(ident(child, nodes) for child in children)
             and ("mesh" not in node or ident(node["mesh"], meshes)), "Invalid glTF node references.")
        for child in children:
            need(child not in parents, "glTF node has multiple or duplicate parents.")
            parents.add(child)
        links.append(children)
    pending = [index for index in range(len(nodes)) if index not in parents]
    visited = 0
    while pending:
        visited += 1
        pending.extend(links[pending.pop()])
    need(visited == len(nodes), "glTF hierarchy contains a cycle.")
    for scene in scenes:
        roots = scene.get("nodes", [])
        need(type(roots) is list and all(ident(index, nodes) and index not in parents for index in roots)
             and len(set(roots)) == len(roots), "Invalid glTF scene root references.")
    need("scene" not in doc or ident(doc["scene"], scenes), "Invalid glTF active scene reference.")
    return {"scenes": len(scenes), "nodes": len(nodes), "meshes": len(meshes), "primitives": primitives,
            "images": len(images), "external_references_not_loaded": len(references), "declared_references": sorted(set(references))}


def build(raw, ext, profile):
    """Preserve original bytes; validation is structural, not runtime support."""
    need(type(ext) is str, "Expected a recognized model extension.")
    ext = ext.removeprefix(".").lower()
    need(ext in ("obj", "gltf", "glb") and type(raw) is bytes and 0 < len(raw) <= LIMIT
         and type(profile) is dict, "Expected bounded model bytes and a pipeline profile.")
    try:
        if ext == "obj":
            metadata = obj(raw)
        elif ext == "glb":
            metadata = gltf(*split_glb(raw))
        else:
            metadata = gltf(raw, None)
    except (Fault, ValueError, TypeError, RecursionError, OverflowError, struct.error) as exc:
        if isinstance(exc, Fault) and exc.data.get("code") == CODE:
            raise
        raise Fault(CODE, "Invalid bounded model structure.") from None
    return {ext: raw}, {"category": "model", "format": ext, "structural_only": True, **metadata}
