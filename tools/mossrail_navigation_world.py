#!/usr/bin/env python3
"""Query tiled native-scale navigation geometry offline and inspect bounded crowd plans."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

from asset_inventory import InventoryError, project_root
from mossrail_document import Fault, decode, write_new
from mossrail_nav_crowd import simulate
from mossrail_nav_mesh import build
from mossrail_nav_router import Router
from mossrail_nav_tiles import TileStore

MAX_PLAN=512*1024
MAX_RESULT=8*1024*1024
MODES={"walk","water","air","vehicle"}
NODE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


def need(ok,message):
    if not ok:
        raise Fault("MR_NAV_WORLD",message)


def read(path):
    with project_root(path.parent) as parent:
        fd=os.open(path.name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=parent)
        with os.fdopen(fd,"rb") as source:
            info=os.fstat(source.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and 0<info.st_size<=MAX_PLAN,
                 "Expected a bounded regular plan file.")
            raw=source.read(MAX_PLAN+1)
            after=os.fstat(source.fileno())
            need(len(raw)==info.st_size==after.st_size and info.st_mtime_ns==after.st_mtime_ns,
                 "The plan changed while it was read.")
    return raw,decode(raw)


def node(value):
    return type(value) is str and NODE.fullmatch(value) is not None


def keys(data,required,optional=()):
    return type(data) is dict and set(required)<=data.keys()<=set(required)|set(optional)


def mode(value):
    return type(value) is str and value in MODES


def preflight(plan):
    need(keys(plan,{"version","initial_active","steps"}) and type(plan["version"]) is int
         and plan["version"]==1 and type(plan["initial_active"]) is list
         and 1<=len(plan["initial_active"])<=64 and type(plan["steps"]) is list
         and 1<=len(plan["steps"])<=64,"Expected a bounded navigation plan v1.")
    for item in plan["steps"]:
        need(type(item) is dict and type(item.get("type")) is str,"A step must declare its operation.")
        verb=item["type"]
        if verb=="route":
            need(keys(item,{"type","src","dst","mode"}) and node(item["src"]) and node(item["dst"])
                 and mode(item["mode"]),"Invalid route endpoints or movement mode.")
        elif verb=="flow":
            need(keys(item,{"type","goal","mode"}) and node(item["goal"]) and mode(item["mode"]),"Invalid flow request.")
        elif verb=="locate":
            need(keys(item,{"type","point","mode","max_distance"}) and type(item["point"]) is list
                 and len(item["point"])==3 and all(finite(value,1e5) for value in item["point"])
                 and mode(item["mode"]) and finite(item["max_distance"],256) and item["max_distance"]>=0,
                 "Invalid point-location request.")
        elif verb=="update":
            need(keys(item,{"type"},{"active","blocked","obstacles"}) and len(item)>1,"An update needs active tiles or a block mask.")
            if "active" in item:
                need(type(item["active"]) is list and 1<=len(item["active"])<=64,"Invalid active tile list.")
            if "blocked" in item:
                blocked=item["blocked"]
                need(type(blocked) is list and len(blocked)<=512 and all(node(v) for v in blocked)
                     and len(set(blocked))==len(blocked),"Invalid blocked region list.")
            if "obstacles" in item:
                boxes=item["obstacles"]
                need(type(boxes) is list and len(boxes)<=64,"Too many navigation obstacle boxes.")
                for box in boxes:
                    need(keys(box,{"min","max"}) and all(type(box[k]) is list and len(box[k])==3
                             and all(finite(v,1e5) for v in box[k]) for k in ("min","max"))
                         and all(a<b for a,b in zip(box["min"],box["max"])),"Invalid world obstacle box.")
        elif verb=="crowd":
            need(keys(item,{"type","agents","ticks"}) and type(item["agents"]) is list
                 and 1<=len(item["agents"])<=16 and type(item["ticks"]) is int
                 and 0<=item["ticks"]<=120,"Invalid local crowd work budget.")
            for actor in item["agents"]:
                need(keys(actor,{"id","start","goal","mode"}) and node(actor["start"]) and node(actor["goal"])
                     and mode(actor["mode"]),"Invalid crowd agent entry.")
        else:
            need(False,"Unknown navigation operation.")
    return plan


def finite(v, bound):
    return type(v) in (float,int) and -bound<=v<=bound


def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def locate(graph,point,access,max_distance,blocked):
    """Orthogonal projection onto a legal authored polygon; layered hits choose nearest height."""
    result=None
    deny=set(blocked)
    for name,region in sorted(graph["nodes"].items()):
        if name in deny or access not in region["modes"]:
            continue
        a,b,c,*_=region["polygon"]
        n=cross(sub(b,a),sub(c,a))
        scale=math.sqrt(dot(n,n))
        if scale<=1e-10:continue
        n=tuple(x/scale for x in n)
        distance=dot(sub(point,a),n)
        if abs(distance)>max_distance or (result is not None and abs(distance)>=result["distance"]):
            continue
        projected=[p-distance*x for p,x in zip(point,n)]
        signs=[]
        vertices=region["polygon"]
        for i,edge in enumerate(vertices):
            diff=sub(vertices[(i+1)%len(vertices)],edge)
            signed=dot(cross(diff,sub(projected,edge)),n)
            signs.append(signed/max(1e-12,math.sqrt(dot(diff,diff))))
        if min(signs)<-1e-8 and max(signs)>1e-8:
            continue
        result={"node":name,"point":projected,"distance":abs(distance)}
    return {"hit":result}


def simplify(points):
    """Only remove an exact, forward collinear portal; retain all jump boundaries."""
    kept=[]
    for current in points:
        kept.append(current)
        while len(kept)>=3 and kept[-2]["kind"]=="portal":
            start,middle,end=(v["point"] for v in kept[-3:])
            a,b=sub(middle,start),sub(end,middle)
            if cross(a,b)!=(0,0,0) or dot(a,b)<0:
                break
            del kept[-2]
    return kept


def mask_obstacles(graph,obstacles):
    """Conservative region-level AABB overlap, not polygon subtraction."""
    result=[]
    for name,data in graph["nodes"].items():
        axes=tuple(zip(*data["polygon"]))
        if any(all(min(dim)<=hi and max(dim)>=lo
                   for dim,lo,hi in zip(axes,b["min"],b["max"])) for b in obstacles):
            result.append(name)
    return sorted(result)


def graph_summary(graph):
    nodes,edges=graph["nodes"],graph["edges"]
    return {"regions":len(nodes),"edges":len(edges),
            "portals":sum(e["kind"]=="portal" for e in edges),
            "off_mesh":sum(e["kind"]=="off_mesh" for e in edges),
            "tiles":sorted({v["tile"] for v in nodes.values()}),
            "modes":sorted({m for row in nodes.values() for m in row["modes"]})}


def execute(store,plan,source_hash):
    preflight(plan)
    initial=store.set_active(plan["initial_active"])
    graph=build(store.documents(),store.links())
    router=Router(graph)
    active=list(initial["active"])
    blocked=[]
    manual=[]
    obstacles=[]
    steps=[]
    accumulated=0
    for item in plan["steps"]:
        verb=item["type"]
        if verb=="route":
            result=router.route(item["src"],item["dst"],item["mode"])
            result["smoothed_waypoints"]=simplify(result["waypoints"])
        elif verb=="flow":
            result=router.flow(item["goal"],item["mode"])
        elif verb=="locate":
            result=locate(graph,item["point"],item["mode"],item["max_distance"],blocked)
        elif verb=="crowd":
            result=simulate(router,item["agents"],item["ticks"])
        else:
            tile_receipt=None
            topology_changed=False
            if "active" in item:
                tile_receipt=store.set_active(item["active"])
                if tile_receipt["active"]!=active:
                    active=list(tile_receipt["active"])
                    topology_changed=True
                    graph=build(store.documents(),store.links())
                    router=Router(graph)
            if "blocked" in item:
                manual=item["blocked"]
            elif topology_changed:
                manual=sorted({name for name in manual if name in graph["nodes"]})
            if "obstacles" in item:
                obstacles=item["obstacles"]
            conservative=mask_obstacles(graph,obstacles)
            blocked=sorted(set(manual)|set(conservative))
            mask=router.update_blocked(blocked)
            result={"tiles":tile_receipt,"graph":graph_summary(graph),
                    "topology_changed":topology_changed,"obstacles":mask,"from_boxes":conservative}
        row={"type":verb,"result":result}
        accumulated+=len(json.dumps(row,ensure_ascii=False,separators=(",",":"),allow_nan=False))
        need(accumulated<=MAX_RESULT-4096,"Report exceeds the navigation output limit.")
        steps.append(row)
    return {"schema":"mossrail.navigation-world/v1","ok":True,"plan_sha256":source_hash,
            "initial":initial,"graph":graph_summary(graph),"steps":steps}


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--out",type=Path,help="Optional new private JSON report")
    a=p.parse_args()
    try:
        raw,plan=read(a.plan)
        report=execute(TileStore(a.manifest),plan,hashlib.sha256(raw).hexdigest())
        payload=json.dumps(report,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode()+b"\n"
        need(len(payload)<=MAX_RESULT,"Report exceeds the navigation output byte limit.")
        if a.out is not None:
            with project_root(a.out.parent) as parent:
                write_new(parent,a.out.name,payload,mode=0o600)
        sys.stdout.buffer.write(payload)
    except (Fault,InventoryError,OSError,ValueError,TypeError,KeyError,RecursionError) as err:
        if isinstance(err,Fault):
            code=err.data.get("code","MR_NAV_WORLD")
        else:
            code=getattr(err,"code","MR_NAV_WORLD")
        print(json.dumps({"ok":False,"diagnostic":code}),file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
