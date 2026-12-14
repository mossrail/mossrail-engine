"""Exact fixed-grid and IEEE delta coding for authored mesh and animation data."""

import base64
from decimal import Decimal
import hashlib
import json
import re
import struct
import zlib

from mossrail_document import Fault, decode

SPEC = "mossrail.optimize-geometry/v1"
STREAM = "mossrail.geometry-delta/v1"
CAP = 1024 * 1024
WIRE_CAP = 4 * CAP
MAX_ITEMS = 131072
MAX_DEPTH = 24
MAX_NUMBER = 2**53 - 1
HEX = re.compile(r"[0-9a-f]{64}\Z")
NULL, FALSE, TRUE, INT, GRID, IEEE, STRING, LIST, VECTOR, MAP = range(10)


def need(ok, message):
    if not ok:
        raise Fault("MR_OPTIMIZE_GEOMETRY", message)


def whole(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def numeric(value):
    return type(value) in (int, float) and -MAX_NUMBER <= value <= MAX_NUMBER


def canon(value):
    try:
        data = json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (UnicodeError, ValueError, RecursionError, TypeError):
        raise Fault("MR_OPTIMIZE_GEOMETRY", "Expected canonical finite JSON data.") from None
    need(len(data) <= CAP, "Canonical geometry or animation data exceeds its byte budget.")
    return data


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def signed(n):
    return 2*n if n >= 0 else -2*n-1


def unsign(n):
    return -(n//2)-1 if n & 1 else n//2


def bits(x):
    return struct.unpack(">Q", struct.pack(">d", x))[0]


class Encoder:
    def __init__(self, precision):
        self.factor = 10**precision
        self.data = bytearray()
        self.prev = {}
        self.count = 0
        self.quantized = 0
        self.ieee = 0

    def unsigned(self, n):
        need(0 <= n < 2**64, "Geometry delta exceeds its varint range.")
        while n >= 128:
            self.data.append((n & 127) | 128)
            n >>= 7
        self.data.append(n)

    def string(self, value):
        need(len(value) <= 8192, "Geometry text exceeds bounds.")
        try:
            raw = value.encode("utf-8")
        except UnicodeError:
            raise Fault("MR_OPTIMIZE_GEOMETRY", "Invalid geometry string.") from None
        need(len(raw) <= 8192, "Geometry string exceeds bounds.")
        self.unsigned(len(raw))
        self.data.extend(raw)

    def delta(self, tag, value, path):
        self.data.append(tag)
        key = tag, path
        prior = self.prev.get(key, 0)
        self.unsigned(prior ^ value if tag == IEEE else signed(value - prior))
        self.prev[key] = value

    def visit(self, node, path=()):
        self.count += 1
        need(self.count <= MAX_ITEMS and len(path) <= MAX_DEPTH and len(self.data) <= WIRE_CAP,
             "Geometry wire structure exceeds bounds.")
        typ = type(node)
        if node is None or typ is bool:
            self.data.append(NULL if node is None else TRUE if node else FALSE)
        elif typ is int:
            need(numeric(node), "Geometry integer exceeds bounds.")
            self.delta(INT, node, path)
        elif typ is float:
            need(numeric(node), "Geometry number must be finite and bounded.")
            scaled = Decimal(str(node)) * self.factor
            if scaled == scaled.to_integral_value() and abs(scaled) <= 2**60-1:
                q = int(scaled)
                if bits(q/self.factor) == bits(node):
                    self.delta(GRID, q, path)
                    self.quantized += 1
                    return
            self.delta(IEEE, bits(node), path)
            self.ieee += 1
        elif typ is str:
            self.data.append(STRING)
            self.string(node)
        elif typ is list:
            need(len(node) <= MAX_ITEMS-self.count, "Geometry list exceeds its item budget.")
            vector = 1 <= len(node) <= 16 and all(numeric(item) for item in node)
            self.data.append(VECTOR if vector else LIST)
            self.unsigned(len(node))
            for i, item in enumerate(node):
                self.visit(item, path + ((i if vector else None),))
        else:
            need(typ is dict and len(node) <= MAX_ITEMS-self.count and all(type(k) is str for k in node),
                 "Unexpected geometry value.")
            self.data.append(MAP)
            self.unsigned(len(node))
            for key in sorted(node):
                self.string(key)
                self.visit(node[key], path + (key,))


class Decoder:
    def __init__(self, wire, precision):
        self.raw = wire
        self.factor = 10**precision
        self.at = self.count = self.quantized = self.ieee = 0
        self.prev = {}

    def byte(self):
        need(self.at < len(self.raw), "Truncated geometry data.")
        result = self.raw[self.at]
        self.at += 1
        return result

    def unsigned(self):
        value = 0
        for i in range(10):
            unit = self.byte()
            value |= (unit & 127) << (i*7)
            if unit < 128:
                need(value < 2**64 and (i == 0 or unit), "Invalid geometry varint.")
                return value
        need(False, "Geometry varint exceeds ten bytes.")

    def string(self):
        size = self.unsigned()
        need(size <= 8192 and self.at+size <= len(self.raw), "Truncated geometry text.")
        try:
            value = self.raw[self.at:self.at+size].decode("utf-8")
        except UnicodeError:
            raise Fault("MR_OPTIMIZE_GEOMETRY", "Invalid geometry UTF-8.") from None
        self.at += size
        return value

    def visit(self, path=()):
        self.count += 1
        need(self.count <= MAX_ITEMS and len(path) <= MAX_DEPTH, "Decoded geometry exceeds bounds.")
        tag = self.byte()
        if tag in (NULL, FALSE, TRUE):
            return (None, False, True)[tag]
        if tag in (INT, GRID, IEEE):
            key = tag, path
            delta = self.unsigned()
            prior = self.prev.get(key, 0)
            v = prior ^ delta if tag == IEEE else prior + unsign(delta)
            self.prev[key] = v
            if tag == IEEE:
                v = struct.unpack(">d", struct.pack(">Q", v))[0]
                self.ieee += 1
            elif tag == GRID:
                need(abs(v) <= 2**60-1, "Invalid fixed-grid value.")
                v /= self.factor
                self.quantized += 1
            need(numeric(v), "Decoded geometry number is out of bounds.")
            return v
        if tag == STRING:
            return self.string()
        need(tag in (LIST, VECTOR, MAP), "Unknown geometry wire tag.")
        n = self.unsigned()
        need(n <= MAX_ITEMS-self.count and (tag != VECTOR or 1 <= n <= 16),
             "Geometry container exceeds its item budget.")
        if tag == MAP:
            result = {}
            for _ in range(n):
                key = self.string()
                need(key not in result, "Duplicate geometry map key.")
                result[key] = self.visit(path + (key,))
            return result
        result = [self.visit(path + ((i if tag == VECTOR else None),)) for i in range(n)]
        need(tag != VECTOR or all(numeric(v) for v in result), "Invalid geometry vector.")
        return result


def pack(value, precision=6):
    need(whole(precision, 0, 9), "Geometry grid precision must be between zero and nine decimals.")
    enc = Encoder(precision)
    enc.visit(value)
    need(0 < len(enc.data) <= WIRE_CAP, "Geometry wire stream exceeds bounds.")
    original = canon(value)
    zipped = zlib.compress(enc.data, 9)
    return {"schema": STREAM, "precision": precision, "wire_bytes": len(enc.data),
            "packed_bytes": len(zipped), "canonical_sha256": _hash(original),
            "canonical_bytes": len(original), "grid_values": enc.quantized, "ieee_values": enc.ieee,
            "data_b64": base64.b64encode(zipped).decode("ascii")}


def unpack(envelope):
    fields = {"schema", "precision", "wire_bytes", "packed_bytes", "canonical_sha256",
              "canonical_bytes", "grid_values", "ieee_values", "data_b64"}
    need(type(envelope) is dict and envelope.keys() == fields and envelope["schema"] == STREAM
         and whole(envelope["precision"], 0, 9) and whole(envelope["wire_bytes"], 1, WIRE_CAP)
         and whole(envelope["packed_bytes"], 1, WIRE_CAP + 4096)
         and whole(envelope["canonical_bytes"], 1, CAP)
         and all(whole(envelope[key], 0, MAX_ITEMS) for key in ("grid_values", "ieee_values"))
         and type(envelope["canonical_sha256"]) is str and HEX.fullmatch(envelope["canonical_sha256"])
         and type(envelope["data_b64"]) is str
         and len(envelope["data_b64"]) == 4*((envelope["packed_bytes"]+2)//3),
         "Malformed geometry stream envelope.")
    try:
        zipdata = base64.b64decode(envelope["data_b64"], validate=True)
        need(len(zipdata) == envelope["packed_bytes"], "Geometry compressed size differs.")
        decoder = zlib.decompressobj()
        wire = decoder.decompress(zipdata, envelope["wire_bytes"] + 1)
        need(decoder.eof and not decoder.unconsumed_tail and not decoder.unused_data
             and len(wire) == envelope["wire_bytes"], "Geometry compressed stream length differs.")
    except (ValueError, zlib.error):
        raise Fault("MR_OPTIMIZE_GEOMETRY", "Invalid compressed geometry data.") from None
    reader = Decoder(wire, envelope["precision"])
    value = reader.visit()
    original = canon(value)
    need(reader.at == len(wire) and len(original) == envelope["canonical_bytes"]
         and reader.quantized == envelope["grid_values"] and reader.ieee == envelope["ieee_values"]
         and _hash(original) == envelope["canonical_sha256"],
         "Restored canonical geometry bytes do not match the pinned original.")
    return value


def _mesh(doc):
    mesh = doc.get("mesh", doc) if type(doc) is dict else None
    need(type(mesh) is dict and type(mesh.get("triangles")) is list, "Expected authored mesh indices.")
    vertices = mesh.get("vertices", mesh.get("positions"))
    need(type(vertices) is list and 1 <= len(vertices) <= 4096 and 1 <= len(mesh["triangles"]) <= 8192,
         "Mesh vertex or triangle count exceeds bounds.")
    for vertex in vertices:
        p = vertex.get("position") if type(vertex) is dict else vertex
        need(type(p) is list and len(p) == 3 and all(numeric(v) for v in p), "Expected a bounded 3D vertex.")
    need(all(type(face) is list and len(face) == 3 and all(whole(i, 0, len(vertices)-1) for i in face)
             for face in mesh["triangles"]), "Mesh index exceeds its vertex count.")
    return mesh, {"vertices": len(vertices), "triangles": len(mesh["triangles"])}


def _animation(doc):
    if type(doc) is dict and doc.get("schema") == "mossrail.anim3d-stream/v1":
        from mossrail_anim3d_stream import unpack as unpack_frames
        blocks = doc.get("blocks")
        need(type(blocks) is list and len(blocks) <= 1200 and
             all(type(b) is dict and whole(b.get("bytes"), 1, CAP) for b in blocks) and
             sum(b["bytes"] for b in blocks) <= CAP, "Animation source stream exceeds decoding bounds.")
        rows = unpack_frames(doc)
        return rows, {"frames": len(rows)}
    if type(doc) is dict and type(doc.get("frames")) is list:
        rows = doc["frames"]
        need(1 <= len(rows) <= 1200 and all(type(row) is dict for row in rows), "Invalid animation frame stream.")
        return rows, {"frames": len(rows)}
    need(type(doc) is dict and type(doc.get("tracks")) is list and type(doc.get("joints")) is list
         and 1 <= len(doc["tracks"]) <= 128 and 1 <= len(doc["joints"]) <= 128,
         "Expected an authored native animation or frame stream.")
    return doc, {"tracks": len(doc["tracks"]), "joints": len(doc["joints"])}


def run(root, spec):
    if type(spec) is str:
        spec = decode(root.read(spec, 16384)[0])
    need(type(spec) is dict and spec.keys() == {"schema", "mesh", "animation", "precision"}
         and spec["schema"] == SPEC and all(type(spec[k]) is str for k in ("mesh", "animation"))
         and whole(spec["precision"], 0, 9), "Invalid optimization geometry specification.")
    reports = {}
    for key, project in (("mesh", _mesh), ("animation", _animation)):
        source = spec[key]
        raw, _ = root.read(source, CAP)
        projection, stats = project(decode(raw))
        stream = pack(projection, spec["precision"])
        restored = unpack(stream)
        need(canon(restored) == canon(projection), "Geometry round trip changed canonical data.")
        reports[key] = {**stats, "path": source, "source_sha256": _hash(raw), "source_bytes": len(raw),
                        "original_encoding": "canonical compact JSON of the selected data",
                        "exact_roundtrip": True, "envelope_bytes": len(canon(stream)),
                        "binary_savings_bytes": stream["canonical_bytes"]-stream["packed_bytes"],
                        "stream": stream}
    return {"schema": "mossrail.optimize-geometry-report/v1", **reports}
