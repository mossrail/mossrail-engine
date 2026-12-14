"""Authored modular LOD selection and an offline UV flat-normal QA bake."""

import hashlib
import math
import re

from PIL import Image

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def _id(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("invalid geometry identifier")
    return value


def _vector(value, size, cap):
    if (not isinstance(value, (list,tuple)) or len(value)!=size or
            any(type(n) not in (int,float) or not -cap<=n<=cap for n in value)):
        raise ValueError("invalid bounded geometry vector")
    return [float(v) for v in value]


def _mesh(mesh):
    if not isinstance(mesh,dict):
        raise ValueError("geometry must be an object")
    source, indices = mesh.get("positions"),mesh.get("triangles")
    if (not isinstance(source,list) or not 3<=len(source)<=65536 or
            not isinstance(indices,list) or not 1<=len(indices)<=32768):
        raise ValueError("geometry size outside limits")
    points = [_vector(p,3,1e7) for p in source]
    faces = []
    for f in indices:
        if (not isinstance(f,(tuple,list)) or len(f)!=3 or
                any(type(i) is not int or not 0<=i<len(points) for i in f) or len(set(f))!=3):
            raise ValueError("invalid face indices")
        faces.append(list(f))
    uv = None
    if "uv" in mesh:
        if not isinstance(mesh["uv"],list) or len(mesh["uv"])!=len(points):
            raise ValueError("UV count must match vertex count")
        uv=[_vector(v,2,1) for v in mesh["uv"]]
        if any(a<0 or b<0 for a,b in uv):
            raise ValueError("UV outside [0,1]")
    return points,faces,uv


def lod_layers(mesh, levels):
    """Compact authored detail-layer subsets. No collapse or synthetic geometry."""
    points, faces, uv = _mesh(mesh)
    layers = mesh.get("layers")
    if not isinstance(layers,list) or len(layers)!=len(faces):
        raise ValueError("one authored layer ID per face required")
    layers = [_id(x) for x in layers]
    all_layers=set(layers)
    if not isinstance(levels,list) or not 1<=len(levels)<=8:
        raise ValueError("LOD requires 1..8 definitions")
    previous=all_layers
    seen=set()
    results=[]
    for i,row in enumerate(levels):
        if not isinstance(row,dict) or row.keys()!={"id","layers"}:
            raise ValueError("invalid LOD definition")
        name = _id(row["id"])
        keep = row["layers"]
        if name in seen or not isinstance(keep,list) or not 1<=len(keep)<=len(previous):
            raise ValueError("duplicate level or invalid layer list")
        selected = {_id(v) for v in keep}
        if len(selected)!=len(keep) or (i==0 and selected!=previous) or (
                i>0 and not selected < previous):
            raise ValueError("LOD0 requires all layers; later levels strict nested subsets")
        keep_face = [j for j,tag in enumerate(layers) if tag in selected]
        keep_vertex = sorted({k for j in keep_face for k in faces[j]})
        idx = {k:j for j,k in enumerate(keep_vertex)}
        data = {"positions":[points[k] for k in keep_vertex],
                "triangles":[[idx[k] for k in faces[j]] for j in keep_face],
                "layers":[layers[j] for j in keep_face]}
        if uv is not None:
            data["uv"]=[uv[k] for k in keep_vertex]
        results.append({"id":name,"mesh":data,"retained_layers":sorted(selected),
                        "omitted_layers":sorted(all_layers-selected),
                        "source_faces":keep_face,"source_vertices":keep_vertex,
                        "face_count":len(keep_face),"vertex_count":len(keep_vertex)})
        previous,seen=selected,seen|{name}
    return {"schema":"mossrail.studio-geometry-lod/v1","mode":"authored-nested-detail-layers",
            "source_face_count":len(faces),"levels":results,
            "no_new_geometry":True,"topology_preservation_guaranteed":False}


def _edge(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def _flat(a,b,c):
    x,y,z=(u-v for u,v in zip(b,a))
    i,j,k=(u-v for u,v in zip(c,a))
    n=(y*k-z*j,z*i-x*k,x*j-y*i)
    length=math.hypot(*n)
    if length<=1e-15:
        return None
    return bytes(max(0,min(255,round((d/length*0.5+0.5)*255))) for d in n)+b"\xff"


def bake_normals(mesh, width, height):
    """Pixel-center UV bake of object-space flat face normals (RGBA8 data).

    UV v=0 maps to bottom. Shared-edge-only samples choose lowest source face
    index; competing face interiors become transparent and are reported.
    Not a continuous UV-overlap detector or high→low/tangent-space transfer.
    """
    if (type(width) is not int or type(height) is not int or
            not 1<=width<=1024 or not 1<=height<=1024):
        raise ValueError("normal atlas dimensions outside limits")
    points,faces,uv=_mesh(mesh)
    if uv is None:
        raise ValueError("normal bake requires vertex UV coordinates")
    count=width*height
    pixels=bytearray(count*4)
    # 0 blank, 1 edge only, 2 a single interior, 3 multiple interiors.
    claims=bytearray(count)
    degenerate_uv,degenerate_geometry=[],[]
    tested=0
    for f, face in enumerate(faces):
        a,b,c= [(uv[i][0]*width,(1-uv[i][1])*height) for i in face]
        area = _edge(a,b,c)
        rgb = _flat(*(points[i] for i in face))
        if rgb is None:
            degenerate_geometry.append(f)
        if abs(area)<=1e-10:
            degenerate_uv.append(f)
        if rgb is None or abs(area)<=1e-10:
            continue
        x0=max(0,math.ceil(min(a[0],b[0],c[0])-0.5))
        y0=max(0,math.ceil(min(a[1],b[1],c[1])-0.5))
        x1=min(width-1,math.floor(max(a[0],b[0],c[0])-0.5))
        y1=min(height-1,math.floor(max(a[1],b[1],c[1])-0.5))
        tested+=max(0,x1-x0+1)*max(0,y1-y0+1)
        if tested>8_388_608:
            raise ValueError("normal atlas sample operation budget exceeded")
        sign=1 if area>0 else -1
        eps=max(1e-10,abs(area)*1e-12)
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                p=(x+0.5,y+0.5)
                edge=min(sign*_edge(a,b,p),sign*_edge(b,c,p),sign*_edge(c,a,p))
                if edge < -eps:
                    continue
                ix=y*width+x
                current=claims[ix]
                if edge>eps:
                    if current>=2:
                        if current==2:
                            claims[ix]=3
                            pixels[4*ix:4*ix+4]=b"\0"*4
                        continue
                    claims[ix]=2
                    pixels[4*ix:4*ix+4]=rgb
                elif not current:
                    claims[ix]=1
                    pixels[4*ix:4*ix+4]=rgb
    conflicts=claims.count(3)
    image=Image.frombytes("RGBA",(width,height),bytes(pixels))
    report={"schema":"mossrail.studio-geometry-normal-bake/v1","size":[width,height],
            "space":"object","encoding":"RGBA8_UNORM_LINEAR","uv_origin":"bottom-left",
            "baked_pixels":claims.count(1)+claims.count(2),"uncovered_pixels":claims.count(0),
            "competing_interior_pixels":conflicts,"examined_samples":tested,
            "degenerate_uv_faces":len(degenerate_uv),"degenerate_geometry_faces":len(degenerate_geometry),
            "degenerate_uv_witness":degenerate_uv[:64],"degenerate_geometry_witness":degenerate_geometry[:64],
            "rgba_sha256":hashlib.sha256(pixels).hexdigest()}
    report["ok"]=bool(report["baked_pixels"] and not (conflicts or degenerate_geometry or degenerate_uv))
    return image,report
