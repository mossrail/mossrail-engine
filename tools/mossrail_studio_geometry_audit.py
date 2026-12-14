"""Bounded indexed-mesh geometry and UV audit; no rasterization or asset I/O."""
from collections import defaultdict
from itertools import product
import math

EPS = 1e-12


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _vec(row, n):
    return (type(row) is list and len(row) == n
            and all(type(x) in (int, float) and -100000 <= x <= 100000 for x in row))


def _mesh(mesh):
    _need(type(mesh) is dict and mesh.keys() == {'positions','triangles','uv'}, 'Expected an exact indexed mesh.')
    pos, tris, uv = (mesh[k] for k in ('positions','triangles','uv'))
    _need(type(pos) is list and 3<=len(pos)<=8192 and all(_vec(row,3) for row in pos)
          and type(uv) is list and len(uv)==len(pos) and all(_vec(row,2) for row in uv),
          'Invalid vertex positions or per-vertex UVs.')
    _need(type(tris) is list and 1<=len(tris)<=16384 and all(type(t) is list and len(t)==3
          and all(type(i) is int and 0<=i<len(pos) for i in t) for t in tris), 'Invalid triangle indices.')
    return pos,tris,uv


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _cross(a,b):
    x,y,z=a; u,v,w=b
    return y*w-z*v, z*u-x*w, x*v-y*u


def _unit(v):
    length=math.hypot(*v)
    return [x/length for x in v] if length>EPS else None


def _add(dst,src,weight=1):
    for i in range(3):
        dst[i] += src[i]*weight


def audit(mesh,texture_size):
    """Object-space area and normalized UVs; density is texels per object-space unit."""
    pos,tris,uv=_mesh(mesh)
    _need(type(texture_size) in (tuple,list) and len(texture_size)==2 and all(
          type(v) is int and 1<=v<=16384 for v in texture_size), 'Invalid texture dimensions.')
    tw,th=texture_size
    edges=defaultdict(list)
    normal,tangent,bitangent=([[0.,0.,0.] for _ in pos] for _ in range(3))
    bad_geo=[]; bad_uv=[]; density=[]; duplicates=[]; seen=set()
    for ti,(a,b,c) in enumerate(tris):
        key=tuple(sorted((a,b,c)))
        if key in seen: duplicates.append(ti)
        seen.add(key)
        e,f=_sub(pos[b],pos[a]),_sub(pos[c],pos[a])
        n=_cross(e,f); area2=math.hypot(*n)
        du,dv=_sub(uv[b],uv[a]); su,sv=_sub(uv[c],uv[a])
        det=du*sv-dv*su
        if abs(det)<=EPS: bad_uv.append(ti)
        if len(set(key))<3 or area2<=EPS:
            bad_geo.append(ti); density.append(None); continue
        for u,v in ((a,b),(b,c),(c,a)):
            edges[min(u,v),max(u,v)].append(u<v)
        for i in (a,b,c): _add(normal[i],n)
        if abs(det)<=EPS:
            density.append(None); continue
        density.append(math.sqrt(abs(det)*tw*th/area2))
        tp=[(x*sv-y*dv)/det for x,y in zip(e,f)]
        bt=[(y*du-x*su)/det for x,y in zip(e,f)]
        for i in (a,b,c):
            _add(tangent[i],tp,area2); _add(bitangent[i],bt,area2)
    normals=[_unit(n) for n in normal]
    tangents=[]
    for n,t,b in zip(normals,tangent,bitangent):
        corrected=None if n is None else _unit([x-y*_dot(n,t) for x,y in zip(t,n)])
        tangents.append(None if corrected is None else [*corrected, -1 if _dot(_cross(n,corrected),b)<0 else 1])
    bounds={'min':[min(v[i] for v in pos) for i in range(3)],'max':[max(v[i] for v in pos) for i in range(3)]}
    return {'schema':'mossrail.studio-geometry-audit/v1','vertices':len(pos),'triangles':len(tris),
            'boundary_edges':[list(k) for k,v in sorted(edges.items()) if len(v)==1],
            'non_manifold_edges':[list(k) for k,v in sorted(edges.items()) if len(v)>2],
            'winding_conflicts':[list(k) for k,v in sorted(edges.items()) if len(v)==2 and v[0]==v[1]],
            'degenerate_triangles':bad_geo,'degenerate_uv_triangles':bad_uv,'duplicate_triangles':duplicates,
            'normals':normals,'tangents_xyzw':tangents,'texels_per_unit':density,
            'aabb':bounds,'collider':{'kind':'aabb',**bounds}}


def weld(mesh,tolerance):
    """Merge vertices only to a same-UV representative within tolerance, not remesh."""
    pos,tris,uv=_mesh(mesh)
    _need(type(tolerance) in (int,float) and (tolerance==0 or 1e-9<=tolerance<=1),
          'Weld tolerance must be zero or in [1e-9,1].')
    reps=[]; coords=[]; tex=[]; bins=defaultdict(list); checks=0
    exact={}
    offsets=tuple(product((-1,0,1),repeat=3))
    for p,t in zip(pos,uv):
        key=tuple(p),tuple(t)
        if key in exact:
            reps.append(exact[key]); continue
        if tolerance:
            cell=tuple(math.floor(v/tolerance) for v in p)
            nearby=[]
            for offset in offsets:
                group=bins.get((tuple(t),tuple(a+b for a,b in zip(cell,offset))),())
                checks+=len(group)
                _need(checks<=1000000,'Weld neighborhood work budget exceeded.')
                nearby.extend(i for i in group if math.dist(coords[i],p)<=tolerance)
            if nearby:
                index=min(nearby)
                exact[key]=index; reps.append(index); continue
        index=len(coords)
        coords.append(list(p)); tex.append(list(t)); reps.append(index); exact[key]=index
        if tolerance: bins[(tuple(t),cell)].append(index)
    result=[]; seen=set(); removed=[]
    for i,old in enumerate(tris):
        out=[reps[v] for v in old]; key=tuple(sorted(out))
        a,b,c=(coords[v] for v in out)
        if len(set(out))<3 or key in seen or math.hypot(*_cross(_sub(b,a),_sub(c,a)))<=EPS:
            removed.append(i); continue
        seen.add(key); result.append(out)
    _need(bool(result),'Weld would remove all faces.')
    return {'mesh':{'positions':coords,'triangles':result,'uv':tex},
            'receipt':{'schema':'mossrail.studio-geometry-weld/v1','vertex_remap':reps,
                       'vertices_merged':len(pos)-len(coords),'removed_triangles':removed,
                       'tolerance':tolerance,'uv_policy':'exact-per-vertex-match','scope':'vertex-weld-only'}}
