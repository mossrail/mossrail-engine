#!/usr/bin/env python3
"""Exact RGBA integration proof for the Oficina static texture path."""
import base64
import copy
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zlib

engine = Path(sys.argv[1]).resolve()

def run(*args, ok=True):
    p = subprocess.run([str(engine), *map(str, args)], capture_output=True, text=True)
    assert p.returncode == (0 if ok else 1), (p.args, p.returncode, p.stdout, p.stderr)
    return json.loads(p.stdout or p.stderr)

def png(w, h, rows):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + r for r in rows))) + chunk(b"IEND", b""))

def pixels(p, coordinates):
    data = p.read_bytes()
    payload = b""
    i = 8
    while i < len(data):
        n, kind = struct.unpack_from(">I4s", data, i)
        val = data[i + 8:i + 8 + n]
        if kind == b"IHDR":
            w, h, *rest = struct.unpack(">IIBBBBB", val)
            assert rest == [8, 6, 0, 0, 0]
        if kind == b"IDAT":
            payload += val
        i += 12+n
    raw = zlib.decompress(payload)
    assert len(raw) == h * (w*4 + 1)
    positions = []
    for x, y in coordinates:
        assert raw[y*(w*4+1)] == 0
        begin = y*(w*4+1) + 1 + x*4
        positions.append(tuple(raw[begin:begin+4]))
    return positions

def uri(mime, b):
    return "data:" + mime + ";base64," + base64.b64encode(b).decode()

def glb(j, b):
    def ck(kind, data, pad):
        data += pad * (-len(data)%4)
        return struct.pack("<II", len(data), kind) + data
    body = ck(0x4E4F534A, json.dumps(j).encode(), b" ") + ck(0x004E4942,b,b"\0")
    return struct.pack("<III", 0x46546C67, 2, 12+len(body)) + body

RED=(255,0,0,17); GREEN=(0,255,0,255); BLUE=(0,0,255,255); WHITE=(255,255,255,255)
tex = png(2,2,[bytes(RED+GREEN),bytes(BLUE+WHITE)])
P = struct.pack("<12f", -2,2,0,-2,-2,0,2,-2,0,2,2,0)
T = [(0,0),(0,1),(1,1),(1,0)]
I = struct.pack("<6H", 0,1,2,0,2,3)

def fixture(wrap=33071, uv=T, storage="local", comp=5126):
    if comp == 5126:
        coords = struct.pack("<8f", *(v for p in uv for v in p))
    elif comp == 5123:
        coords = struct.pack("<8H", *(round(v*65535) for p in uv for v in p))
    else:
        # Each VEC2 u8 padded to the mandatory 4-byte vertex stride.
        coords = b"".join(struct.pack("<BBBB",round(a*255),round(b*255),0,0) for a,b in uv)
    data = P+coords+I
    j = {"asset":{"version":"2.0"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[{"mesh":0}],
         "meshes":[{"primitives":[{"attributes":{"POSITION":0,"TEXCOORD_0":1},"indices":2,"material":0}]}],
         "materials":[{"pbrMetallicRoughness":{"baseColorFactor":[1,.5,1,1],"baseColorTexture":{"index":0}}}],
         "textures":[{"sampler":0,"source":0}],
         "samplers":[{"wrapS":wrap,"wrapT":33071,"minFilter":9728,"magFilter":9728}],
         "images":[],
         "buffers":[{"byteLength":len(data)}],
         "bufferViews":[{"buffer":0,"byteOffset":0,"byteLength":len(P)},
                        {"buffer":0,"byteOffset":len(P),"byteLength":len(coords)},
                        {"buffer":0,"byteOffset":len(P)+len(coords),"byteLength":len(I)}],
         "accessors":[{"bufferView":0,"componentType":5126,"count":4,"type":"VEC3","min":[-2,-2,0],"max":[2,2,0]},
                      {"bufferView":1,"componentType":comp,"count":4,"type":"VEC2"},
                      {"bufferView":2,"componentType":5123,"count":6,"type":"SCALAR"}]}
    if comp != 5126:
        j["accessors"][1]["normalized"]=True
    if comp==5121:
        j["bufferViews"][1]["byteStride"]=4
    if storage == "glb":
        j["buffers"][0]["byteLength"]+=len(tex)
        j["images"]=[{"mimeType":"image/png","bufferView":3}]
        j["bufferViews"].append({"buffer":0,"byteOffset":len(data),"byteLength":len(tex)})
        return j,data+tex
    j["buffers"][0]["uri"]=uri("application/octet-stream",data)
    j["images"]=[{"uri":"tile.png" if storage=="local" else uri("image/png",tex)}]
    return j,data

with tempfile.TemporaryDirectory(prefix="oficina-texture-") as tmp:
    t=Path(tmp)
    def imported(name, storage="local", param=None, expect=True, **kwargs):
        j,b=fixture(storage=storage,**kwargs)
        if param:
            param(j)
        source=t/(name+(".glb" if storage=="glb" else ".gltf"))
        if storage=="glb":
            source.write_bytes(glb(j,b))
        else:
            source.write_text(json.dumps(j))
        out=t/(name+".maquette.json")
        result=run("mesh","import","--in",source,"--out",out,"--json",ok=expect)
        assert out.exists()==expect,(name,result)
        return result,out

    def render(name,path,ok=True):
        p=t/name
        r=run("workshop","maquette","--in",path,"--out",p,ok=ok)
        assert p.exists()==ok
        return r,p/"front.png"

    (t/"tile.png").write_bytes(tex)
    expected=[(255,0,0,255),(0,188,0,255),(0,0,255,255),(255,188,255,255)]
    probes=[(33,33),(63,33),(33,63),(63,63)]
    spec_data=[]
    zero=0
    # Check real interpolation, PNG origin, three storage modes, normalized index conversion, and alpha obeys opaque.
    for label,source,ctype in [("local","local",5126),("embed","uri",5126),("bin","glb",5126),
                               ("uint8","local",5121),("uint16","local",5123)]:
        q,p=imported(label,source,comp=ctype)
        spec_data.append(p.read_bytes())
        assert q["texture_count"]==1 and q["texture_hashes"]["texture_0"]
        r,img=render("raster-"+label,p)
        assert r["texture_count"]==1 and r["triangles"]==2
        assert pixels(img,probes)==expected
    assert len(set(spec_data))==1, "different source paths must produce identical editable maquette bytes"

    origin_json=json.loads(spec_data[0]);origin_json["light"]=[0,0,-1]
    dark=t/"dark.json";dark.write_text(json.dumps(origin_json))
    q,img=render("dark-raster",dark)
    bright=pixels(img,probes)
    assert bright==[(196,0,0,255),(0,143,0,255),(0,0,196,255),(196,143,196,255)],bright

    wide=[(-1,0),(-1,1),(1,1),(1,0)]
    for wrap,pair in [(10497,(RED,GREEN)),(33648,(GREEN,RED)),(33071,(RED,RED))]:
        r,p=imported("wrap-"+str(wrap),wrap=wrap,uv=wide)
        r,img=render("raster-wrap-"+str(wrap),p)
        observed=pixels(img,[(30,32),(36,32)])
        assert observed==[(255,0,0,255) if color==RED else (0,188,0,255) for color in pair],(wrap,observed)
    r,p=imported("linear",param=lambda j:j["samplers"][0].update(minFilter=9729,magFilter=9729))
    assert any("nearest" in v for v in r["warnings"])

    (t/"large.png").write_bytes(png(257,2,[bytes(257*4),bytes(257*4)]))
    (t/"corrupt.png").write_bytes(tex[:-10])
    (t/"nonsense.png").write_bytes(b"not png data")
    bad=[
        ("dimensions",lambda j:j["images"][0].update(uri="large.png")),
        ("corrupt",lambda j:j["images"][0].update(uri="corrupt.png")),
        ("invalid",lambda j:j["images"][0].update(uri="nonsense.png")),
        ("hidden-remote",lambda j:j["images"][0].update(uri="https://example.invalid/image.png")),
        ("escape",lambda j:j["images"][0].update(uri="../tile.png")),
        ("uv-count",lambda j:j["accessors"][1].update(count=1)),
        ("coordinate-set",lambda j:j["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"].update(texCoord=2)),
        ("bad-wrap",lambda j:j["samplers"][0].update(wrapS=0)),
        ("unsupported-mime",lambda j:j["images"][0].update(mimeType="image/jpeg")),
        ("missing-image",lambda j:j.update(images=[])),
        ("texture-buffer-length",lambda j:j["bufferViews"][3].update(byteLength=1_000_000)),
    ]
    for name,patch in bad:
        imported(name,param=patch,storage="glb" if name=="texture-buffer-length" else "local",expect=False)
    origin_json["textures"]["texture_0"]["rgb8"]="xx"
    broken=t/"bad-texture-maquette.json";broken.write_text(json.dumps(origin_json))
    render("bad-spec-raster",broken,ok=False)
    print("static texture: 5 exact raster sources, 3 wrap modes, 4 lit pixel colors, 12 invalid cases")
