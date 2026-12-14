"""Strict ASCII USDA 1.0 static Mesh subset; never invokes USD composition."""

import hashlib
import math
import re

from mossrail_document import fail

NUMBER = r"[+-]?(?:(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)"
TOKEN = re.compile(r'\s+|#[^\r\n]*|"' + r'[A-Za-z_][A-Za-z0-9_-]{0,63}"|' +
                   NUMBER + r'|[A-Za-z_][A-Za-z0-9_:]*|[{}()\[\],=]')
INTEGER = re.compile(r"[+-]?\d{1,9}\Z")
FIELDS = {
    ("point3f", "[]", "points"): (3, False),
    ("int", "[]", "faceVertexCounts"): (0, True),
    ("int", "[]", "faceVertexIndices"): (0, True),
    ("texCoord2f", "[]", "primvars:st"): (2, False),
}


def need(condition, message):
    if not condition:
        fail("MR_STUDIO_USDA", message)


class _Read:
    def __init__(self, source):
        self.items = []
        pos = 0
        while pos < len(source):
            match = TOKEN.match(source, pos)
            need(match is not None, "Unsupported token in the static USDA subset.")
            token = match[0]
            pos = match.end()
            if not token.isspace() and not token.startswith("#"):
                self.items.append(token)
        self.items.append(None)
        self.i = 0

    def peek(self):
        return self.items[self.i]

    def take(self, expected=None):
        item = self.peek()
        need(item is not None and (expected is None or item == expected),
             "Missing or unexpected USDA token.")
        self.i += 1
        return item

    def number(self, integer=False):
        token = self.take()
        need(len(token) <= 40 and bool(INTEGER.fullmatch(token) if integer else
                                       re.fullmatch(NUMBER, token)), "Invalid numeric value.")
        value = int(token) if integer else float(token)
        need(math.isfinite(value) and abs(value) <= 1e9, "Numeric value exceeds the USDA bound.")
        return value

    def array(self, width, integer):
        self.take("[")
        result = []
        while self.peek() != "]":
            need(len(result) < 12288, "USDA array exceeds its item bound.")
            if width:
                self.take("(")
                row = [self.number()]
                for _ in range(width - 1):
                    self.take(",")
                    row.append(self.number())
                self.take(")")
            else:
                row = self.number(integer)
            result.append(row)
            if self.peek() != ",":
                break
            self.take(",")
        self.take("]")
        return result


def parse_usda(raw):
    """Return source-wound triangles, optional per-vertex UV, meters and Y-up.

    Accepts explicit metersPerUnit/upAxis; one def Mesh with subdivisionScheme
    none; triangle faces; optionally matching vertex-interpolated primvars:st.
    No external references, nested prims, asset paths, animation or variants.
    """
    need(type(raw) is bytes and 1 <= len(raw) <= 262144, "Expected bounded USDA bytes.")
    header, sep, body = raw.partition(b"\n")
    need(sep and header.removesuffix(b"\r") == b"#usda 1.0", "Expected a USDA 1.0 header.")
    try:
        source = body.decode("ascii")
    except UnicodeDecodeError:
        need(False, "The supported USDA source must be ASCII.")
    stream = _Read(source)
    stream.take("(")
    meta = {}
    while stream.peek() != ")":
        key = stream.take()
        need(key in {"metersPerUnit", "upAxis"} and key not in meta, "Unsupported stage metadata.")
        stream.take("=")
        meta[key] = stream.number() if key == "metersPerUnit" else stream.take()
    stream.take(")")
    need(meta.keys() == {"metersPerUnit", "upAxis"} and 1e-9 <= meta["metersPerUnit"] <= 1e6
         and meta["upAxis"] in ('"Y"', '"Z"'), "Declare positive metersPerUnit and Y or Z upAxis.")
    stream.take("def")
    stream.take("Mesh")
    name = stream.take()
    need(name.startswith('"'), "Expected a quoted Mesh name.")
    stream.take("{")
    properties = {}
    while stream.peek() != "}":
        kind = stream.take()
        if kind == "uniform":
            stream.take("token")
            stream.take("subdivisionScheme")
            need("subdivisionScheme" not in properties, "Duplicate mesh property.")
            stream.take("=")
            properties["subdivisionScheme"] = stream.take('"none"')
            continue
        stream.take("[")
        stream.take("]")
        field = stream.take()
        key = kind, "[]", field
        need(key in FIELDS and field not in properties, "Unsupported or duplicate mesh property.")
        stream.take("=")
        properties[field] = stream.array(*FIELDS[key])
        if field == "primvars:st":
            stream.take("(")
            stream.take("interpolation")
            stream.take("=")
            stream.take('"vertex"')
            stream.take(")")
    stream.take("}")
    need(stream.peek() is None, "Only one self-contained Mesh prim is supported.")
    need({"subdivisionScheme", "points", "faceVertexCounts", "faceVertexIndices"} <= properties.keys(),
         "Mesh is missing required static topology properties.")
    points, counts, indices = (properties[key] for key in ("points", "faceVertexCounts", "faceVertexIndices"))
    need(3 <= len(points) <= 4096 and 1 <= len(counts) <= 4096 and all(n == 3 for n in counts)
         and len(indices) == 3 * len(counts) and all(0 <= n < len(points) for n in indices),
         "Expected bounded triangle faces with valid point indices.")
    triangles = [indices[i:i+3] for i in range(0, len(indices), 3)]
    for tri in triangles:
        a, b, c = (points[i] for i in tri)
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        need(any(u[i]*v[j] != u[j]*v[i] for i, j in ((0, 1), (0, 2), (1, 2))),
             "Degenerate USDA triangle.")
    scale, axis = meta["metersPerUnit"], meta["upAxis"][1]
    geometry = [(x, y, z) if axis == "Y" else (x, z, -y) for x, y, z in points]
    positions = [[0.0 if component == 0 else component * scale for component in p] for p in geometry]
    need(all(abs(component) <= 1e9 for p in positions for component in p),
         "The normalized metric coordinates exceed the output bound.")
    uv = properties.get("primvars:st")
    need(uv is None or len(uv) == len(points), "UVs require exactly one coordinate per vertex.")
    return {"positions": positions, "triangles": triangles, "uv": uv,
            "metadata": {"meters_per_unit": scale, "up_axis": axis, "source_sha256": hashlib.sha256(raw).hexdigest(),
                         "mesh_name": name[1:-1], "source_faces": len(counts)}}
