"""Validate a sparse 3D navigation surface and assemble mode-aware portals."""
import math
import re

from mossrail_document import Fault

SCHEMA = "MR_NAV_MESH_SCHEMA"
GEOMETRY = "MR_NAV_MESH_GEOMETRY"
REFERENCE = "MR_NAV_MESH_REFERENCE"
MAX_TILES = 32
MAX_REGIONS = 512
MAX_TILE_REGIONS = 256
MAX_LINKS = 256
MAX_VERTICES = 16
MAX_COORD = 100_000
MAX_REGION_COST = 10_000
MAX_LINK_COST = 1_000_000_000
MAX_SAT_WORK = 2_000_000
COST_SCALE = 1_000
EPS = 1e-7
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
MODES = frozenset(("air","walk","water","vehicle"))


def need(ok,code,message):
    if not ok:
        raise Fault(code,message)


def exact(value,keys):
    return type(value) is dict and value.keys() == keys


def ident(value):
    return type(value) is str and ID.fullmatch(value) is not None


def qualified(value):
    return type(value) is str and value.count(".")==1 and all(ident(p) for p in value.split("."))


def integer(value,low,high):
    return type(value) is int and low <= value <= high


def reading_modes(value):
    need(type(value) is list and 1 <= len(value) <= len(MODES)
         and all(type(mode) is str and mode in MODES for mode in value) and len(set(value))==len(value),
         SCHEMA,"Expected a unique, nonempty set of supported navigation modes.")
    return set(value)


def point(raw):
    need(type(raw) is list and len(raw)==3 and all(type(v) in (float,int) and -MAX_COORD<=v<=MAX_COORD
         for v in raw),GEOMETRY,"Expected finite bounded XYZ coordinates.")
    return tuple(0.0 if item==0 else float(item) for item in raw)


def vector(a,b):
    return a[0]-b[0],a[1]-b[1],a[2]-b[2]


def scale(a,n):
    return a[0]*n,a[1]*n,a[2]*n


def plus(a,b):
    return a[0]+b[0],a[1]+b[1],a[2]+b[2]


def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def length(a):
    return math.hypot(*a)


def segment(a,b):
    return (a,b) if a<b else (b,a)


def polygon(raw):
    need(type(raw) is list and 3 <= len(raw) <= MAX_VERTICES,GEOMETRY,
         "Navigation regions require 3–16 convex coplanar vertices.")
    pts = tuple(point(row) for row in raw)
    need(len(set(pts))==len(pts),GEOMETRY,"Navigation polygon has a repeated vertex.")
    origin = pts[0]
    normal = cross(vector(pts[1],origin),vector(pts[2],origin))
    magnitude = length(normal)
    need(magnitude>EPS,GEOMETRY,"Navigation polygon has a degenerate initial corner.")
    normal = scale(normal,1/magnitude)
    need(all(abs(dot(normal,vector(v,origin)))<=EPS for v in pts),GEOMETRY,
         "Navigation polygon vertices are not coplanar.")
    inward = []
    for i,start in enumerate(pts):
        j = (i+1)%len(pts)
        edge = vector(pts[j],start)
        size = length(edge)
        need(size>EPS,GEOMETRY,"Navigation polygon has a degenerate edge.")
        axis = scale(cross(normal,edge),1/size)
        need(all(dot(axis,vector(v,start))>EPS for k,v in enumerate(pts) if k not in (i,j)),
             GEOMETRY,"Navigation polygon must be strictly convex and uniformly wound.")
        inward.append(axis)

    mass, center = 0.0,(0.0,0.0,0.0)
    # Area-weighted triangle fan in local coordinates gives the true centroid
    # for irregular/non-triangular convex authored regions.
    for i in range(1,len(pts)-1):
        a,b = vector(pts[i],origin),vector(pts[i+1],origin)
        area2 = length(cross(a,b))
        mass += area2
        center = plus(center,scale(plus(a,b),area2))
    need(mass>EPS,GEOMETRY,"Navigation polygon has no usable area.")
    center = plus(origin,scale(center,1/(3*mass)))
    extrema = tuple((min(channel),max(channel)) for channel in zip(*pts))
    return pts,normal,tuple(inward),center,extrema


def separate_coplanar(geometries):
    work = 0
    for i,a in enumerate(geometries):
        for b in geometries[:i]:
            if any(p[1]<q[0]-EPS or q[1]<p[0]-EPS for p,q in zip(a[4],b[4])):
                continue
            ap,an,axes_a,_,_ = a
            bp,bn,axes_b,_,_ = b
            if abs(dot(an,bn)) < 1-EPS or any(abs(dot(an,vector(v,ap[0])))>EPS for v in bp):
                continue
            ar = [vector(v,ap[0]) for v in ap]
            br = [vector(v,ap[0]) for v in bp]
            for axis in axes_a+axes_b:
                work += len(ar)+len(br)
                need(work<=MAX_SAT_WORK,GEOMETRY,"Navigation coplanar overlap work exceeds its budget.")
                left = [dot(axis,v) for v in ar]
                right = [dot(axis,v) for v in br]
                if min(max(left),max(right))-max(min(left),min(right))<=EPS:
                    break
            else:
                raise Fault(GEOMETRY,"Coplanar navigation polygons overlap with positive area.")


def build(tiles,links):
    """Build typed graph from active tile documents and already pinned manifest links.

    A tile prefix absent from the loaded set denotes a lazy/inactive endpoint;
    the manifest loader validates that prefix against the complete manifest.
    """
    need(type(tiles) is list and len(tiles)<=MAX_TILES and type(links) is list and len(links)<=MAX_LINKS,
         SCHEMA,"Expected bounded arrays of active tiles and off-mesh links.")
    nodes,edges,edge_faces,active = {},[],{},set()
    geometries = []
    for tile in tiles:
        need(exact(tile,{"version","id","regions"}) and type(tile["version"]) is int and tile["version"]==1
             and ident(tile["id"]) and tile["id"] not in active
             and type(tile["regions"]) is list and len(tile["regions"])<=MAX_TILE_REGIONS,
             SCHEMA,"Invalid or duplicate active navigation tile.")
        tile_id = tile["id"]
        active.add(tile_id)
        for region in tile["regions"]:
            need(exact(region,{"id","polygon","cost","modes"}) and ident(region["id"])
                 and integer(region["cost"],1,MAX_REGION_COST),SCHEMA,"Malformed navigation region.")
            name = tile_id+"."+region["id"]
            need(name not in nodes and len(nodes)<MAX_REGIONS,SCHEMA,"Duplicate or excessive navigation region.")
            modes = reading_modes(region["modes"])
            geometry = polygon(region["polygon"])
            pts,_,_,center,_ = geometry
            geometries.append(geometry)
            nodes[name] = {"center":list(center),"modes":sorted(modes),"cost":region["cost"],
                           "tile":tile_id,"polygon":[list(v) for v in pts]}
            for i,p in enumerate(pts):
                edge = segment(p,pts[(i+1)%len(pts)])
                owners = edge_faces.setdefault(edge,[])
                need(len(owners)<2,GEOMETRY,"A portal edge belongs to more than two regions.")
                owners.append(name)
    separate_coplanar(geometries)

    def edge_out(edge_id,src,dst,cost,modes,kind,point):
        edges.append({"id":edge_id,"src":src,"dst":dst,"cost":cost,"modes":sorted(modes),
                      "kind":kind,"point":list(point) if point is not None else None})

    neighbor_pairs = set()
    for (a,b),owners in sorted(edge_faces.items()):
        if len(owners)!=2:
            continue
        src,dst = sorted(owners)
        need((src,dst) not in neighbor_pairs,GEOMETRY,"Two regions claim more than one full shared edge.")
        neighbor_pairs.add((src,dst))
        ns,nd = nodes[src],nodes[dst]
        modes = set(ns["modes"])&set(nd["modes"])
        if not modes:
            continue
        middle = scale(plus(a,b),.5)
        cost = max(1,math.ceil(COST_SCALE * (math.dist(ns["center"],middle)*ns["cost"] +
                                           math.dist(nd["center"],middle)*nd["cost"])))
        edge_out("portal:"+src+":"+dst,src,dst,cost,modes,"portal",middle)
        edge_out("portal:"+dst+":"+src,dst,src,cost,modes,"portal",middle)

    link_ids = set()
    for row in links:
        need(exact(row,{"id","src","dst","cost","modes","bidirectional"}) and ident(row["id"])
             and row["id"] not in link_ids and integer(row["cost"],1,MAX_LINK_COST)
             and type(row["bidirectional"]) is bool,SCHEMA,"Malformed or duplicate off-mesh link.")
        link_id,src,dst = (row[k] for k in ("id","src","dst"))
        link_ids.add(link_id)
        need(qualified(src) and qualified(dst) and src!=dst,REFERENCE,
             "Off-mesh link needs distinct, tile-qualified endpoints.")
        modes = reading_modes(row["modes"])
        for name in (src,dst):
            if name.split(".")[0] in active:
                need(name in nodes,REFERENCE,"Off-mesh link references a missing region in an active tile.")
        if src not in nodes or dst not in nodes:
            continue
        modes &= set(nodes[src]["modes"])&set(nodes[dst]["modes"])
        if modes:
            edge_out(link_id,src,dst,row["cost"],modes,"off_mesh",None)
            if row["bidirectional"]:
                edge_out(link_id+":reverse",dst,src,row["cost"],modes,"off_mesh",None)

    return {"nodes":dict(sorted(nodes.items())),
            "edges":sorted(edges,key=lambda edge:(edge["src"],edge["dst"],edge["kind"],edge["id"]))}
