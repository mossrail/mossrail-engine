#!/usr/bin/env python3
"""Integration: real CLI import, geometry/material verification, native maquette raster."""
import base64
import copy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

engine = Path(sys.argv[1]).resolve()

def run(*args, ok=True):
    returncode = 0 if ok else 1
    p = subprocess.run([str(engine), *map(str, args)], text=True, capture_output=True)
    assert p.returncode == returncode, (p.args, p.returncode, p.stdout, p.stderr)
    return json.loads(p.stdout)

def glb(j, b, *, additional=()):
    def chunk(data, kind, pad):
        data += pad * (-len(data) % 4)
        return struct.pack("<II", len(data), kind) + data
    payload = (chunk(json.dumps(j).encode(), 0x4E4F534A, b" ")
               + chunk(b, 0x004E4942, b"\x00"))
    for data, kind in additional:
        payload += chunk(data, kind, b"\x00")
    return struct.pack("<III", 0x46546C67, 2, len(payload) + 12) + payload

# Two pass-through components while testing byteStride and POSITION byteOffset.
bin_data = b"".join(struct.pack("<ffff", 11, *v) for v in ((0, 0, 0), (2, 0, 0), (0, 1, 0)))
bin_data += struct.pack("<HHH", 0, 1, 2)
sz = len(bin_data)
s = math.sqrt(.5)
j = {
    "asset": {"version": "2.0", "generator": "Oficina integration fixtures"},
    "scene": 1,
    "scenes": [{"nodes": [3]}, {"nodes": [0, 2]}],
    "nodes": [
        {"translation": [3, 4, 2], "children": [1]},
        {"scale": [-1, 2, 1], "rotation": [0, 0, s, s], "mesh": 0},
        {"matrix": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 3, 1, 0, 1], "mesh": 1},
        {"translation": [90000, 0, 0], "mesh": 1},
    ],
    "meshes": [
        {"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]},
        {"primitives": [{"attributes": {"POSITION": 0}, "material": 1, "mode": 4}]},
    ],
    "materials": [
        {"pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.1, 0.0, 1.0]}},
        {"pbrMetallicRoughness": {"baseColorFactor": [0, .4, 1, 1], "baseColorTexture": {"index": 0}}},
    ],
    "textures": [{"source": 0}],
    "images": [{"uri": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+lh94AAAAASUVORK5CYII="}],
    "accessors": [
        {"bufferView": 0, "byteOffset": 4, "componentType": 5126, "count": 3, "type": "VEC3", "min": [0, 0, 0], "max": [2, 1, 0]},
        {"bufferView": 1, "componentType": 5123, "count": 3, "type": "SCALAR"},
    ],
    "bufferViews": [
        {"buffer": 0, "byteOffset": 0, "byteLength": 48, "byteStride": 16},
        {"buffer": 0, "byteOffset": 48, "byteLength": 6},
    ],
    "buffers": [{"byteLength": sz}],
}

with tempfile.TemporaryDirectory(prefix="oficina-mesh-") as stage:
    t = Path(stage)
    g = t / "hierarchy.glb"
    g.write_bytes(glb(j, bin_data, additional=((b"future", 0x41414141),)))
    output = t / "imported.json"
    r = run("mesh", "import", "--in", g, "--out", output, "--json")
    assert r["format"] == "glb2" and r["scene_index"] == 1
    assert r["triangle_count"] == r["primitive_count"] == r["material_count"] == 2
    assert "Textures are not sampled" in " ".join(r["warnings"])
    assert len(r["input_hash"]) >= 8 and len(r["maquette_hash"]) >= 8
    spec = json.loads(output.read_text())
    meshes = spec["meshes"]
    assert spec["materials"]["material_0"][2] == "#bc5900"
    assert spec["materials"]["material_1"][2] == "#00aaff"
    assert meshes[0]["triangles"] == [[0, 2, 1]], "mirrored matrix must restore winding"
    assert meshes[1]["triangles"] == [[0, 1, 2]]
    center = r["normalization"]["center"]
    scaling = r["normalization"]["scale"]
    def unnormalize(points):
        return [[round(value / scaling + center[axis], 7) for axis, value in enumerate(p)] for p in points]
    assert unnormalize(meshes[0]["vertices"]) == [[3, 4, 2], [3, 2, 2], [1, 4, 2]]
    assert unnormalize(meshes[1]["vertices"]) == [[3, 1, 0], [5, 1, 0], [3, 2, 0]]
    r2 = run("workshop", "maquette", "--in", output, "--out", t / "projection")
    assert r2["triangles"] == 2 and r2["views"][0]["pixels"] > 100
    assert not any(v["clipped"] for v in r2["views"])
    assert (t / "projection" / "front.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    # Two coincident orthographic triangles in different depths and different
    # material ramps; output pixel must be the near one in both file orders.
    def identify_rgba(buf, x, y):
        at = 8
        raster = b""
        while at < len(buf):
            n, kind = struct.unpack_from(">I4s", buf, at)
            data = buf[at + 8 : at + 8 + n]
            if kind == b"IHDR":
                w, h = struct.unpack_from(">II", data)
            elif kind == b"IDAT":
                raster += data
            at += 12 + n
        inflated = zlib.decompress(raster)
        assert len(inflated) == (4 * w + 1) * h and inflated[y * (4 * w + 1)] == 0
        i = y * (4 * w + 1) + x * 4 + 1
        return tuple(inflated[i : i + 4])

    occlusion = copy.deepcopy(j)
    occlusion["nodes"] = [{"translation": [0, 0, 2], "mesh": 0}, {"mesh": 1}]
    occlusion["scenes"] = [{"nodes": [0, 1]}]
    occlusion["scene"] = 0
    rendered = []
    for k, order in enumerate(([0, 1], [1, 0])):
        occlusion["scenes"][0]["nodes"] = order
        g_other, o_other = t / f"depth-{k}.glb", t / f"depth-{k}.json"
        g_other.write_bytes(glb(occlusion, bin_data))
        run("mesh", "import", "--in", g_other, "--out", o_other, "--json")
        img = t / f"raster-{k}"
        run("workshop", "maquette", "--in", o_other, "--out", img)
        png = (img / "front.png").read_bytes()
        # Inside the overlapping triangles, not on a shared sampled edge.
        assert identify_rgba(png, 42, 51) == (188, 89, 0, 255)
        rendered.append(png)
    assert rendered[0] == rendered[1]

    # Same material and geometry through embedded-data and local-buffer alternatives.
    ext = t / "hierarchy.gltf"
    bin_file = t / "small.bin"
    bin_file.write_bytes(bin_data)
    y = copy.deepcopy(j)
    y["buffers"][0]["uri"] = "small.bin"
    for k, uri in enumerate(("small.bin", "data:application/octet-stream;base64," + base64.b64encode(bin_data).decode())):
        y["buffers"][0]["uri"] = uri
        ext.write_text(json.dumps(y))
        other = t / f"hierarchy-{k}.json"
        x = run("mesh", "import", "--in", ext, "--out", other, "--json")
        assert x["format"] == "gltf2" and x["maquette_hash"] == r["maquette_hash"]
        assert other.read_bytes() == output.read_bytes()
    # Both other legal unsigned index widths.
    for component, packing in [(5121, "<BBB"), (5125, "<III")]:
        varied = copy.deepcopy(j)
        alternate_data = bin_data[:48] + struct.pack(packing, 0, 1, 2)
        varied["accessors"][1]["componentType"] = component
        varied["bufferViews"][1]["byteLength"] = len(alternate_data) - 48
        varied["buffers"][0]["byteLength"] = len(alternate_data)
        g_other, o_other = t / f"width-{component}.glb", t / f"width-{component}.json"
        g_other.write_bytes(glb(varied, alternate_data))
        run("mesh", "import", "--in", g_other, "--out", o_other, "--json")
        assert o_other.read_bytes() == output.read_bytes()
    # No replacing even a valid target.
    run("mesh", "import", "--in", g, "--out", output, "--json", ok=False)
    assert json.loads(output.read_text()) == spec

    cases = []
    def failure(label, modify):
        obj = copy.deepcopy(j)
        modify(obj)
        cases.append((label, glb(obj, bin_data)))
    failure("buffer-bounds", lambda z: z["bufferViews"][0].update(byteLength=47))
    failure("norm", lambda z: z["accessors"][0].update(normalized=True))
    failure("sparse", lambda z: z["accessors"][0].update(sparse={}))
    failure("index-count", lambda z: z["accessors"][1].update(count=2))
    failure("zero-offset", lambda z: z["accessors"][0].update(byteOffset=3))
    failure("cycle", lambda z: z["nodes"][1].update(children=[0]))
    failure("two-parents", lambda z: z["nodes"][2].update(children=[1]))
    failure("mode", lambda z: z["meshes"][1]["primitives"][0].update(mode=5))
    failure("skin", lambda z: z.update(skins=[{}]))
    failure("animation", lambda z: z.update(animations=[{}]))
    failure("morph", lambda z: z["meshes"][0]["primitives"][0].update(targets=[{}]))
    failure("required-extension", lambda z: z.update(extensionsRequired=["KHR_draco_mesh_compression"]))
    failure("alpha", lambda z: z["materials"][0].update(alphaMode="BLEND"))
    failure("bad-version", lambda z: z["asset"].update(version="1.0"))
    failure("bad-quaternion", lambda z: z["nodes"][1].update(rotation=[0, 0, 0, 0]))
    failure("matrix-plus-trs", lambda z: z["nodes"][2].update(translation=[0, 0, 0]))
    cases.extend([
        ("lied-length", g.read_bytes()[:-1]),
        ("bad-index", glb(j, bin_data[:-2] + struct.pack("<H", 4))),
        ("nonfinite", glb(j, bin_data[:4] + struct.pack("<f", float("inf")) + bin_data[8:])),
        ("zero-area", glb(j, bin_data[:-2] + struct.pack("<H", 0))),
        ("nesting", ("[" * 100 + "0" + "]" * 100).encode()),
    ])
    for label, data in cases:
        source, out = t / (label + ".glb"), t / (label + ".json")
        source.write_bytes(data)
        bad = run("mesh", "import", "--in", source, "--out", out, "--json", ok=False)
        assert not out.exists() and not bad.get("ok", True), (label, bad)

    for uri in ["https://example.invalid/file.bin", "../file.bin", "/etc/hosts",
                "data:application/octet-stream;base64,@@@@", "alias.bin"]:
        # Fixture for dependency boundary: relative name with an escaping target.
        alias = t / "alias.bin"
        if not alias.is_symlink():
            alias.symlink_to("/etc/hosts")
        y["buffers"][0]["uri"] = uri
        ext.write_text(json.dumps(y))
        no_out = t / "rejected.json"
        run("mesh", "import", "--in", ext, "--out", no_out, "--json", ok=False)
        assert not no_out.exists()

    print(f"glTF/GLB: 3 valid transports, 3 index widths, native depth raster, {len(cases) + 6} rejected inputs/mutations")
