"""Seeded native-preview procedural generation with explicit, checked boundaries."""
from collections import Counter, deque
from hashlib import sha256

from mossrail_document import Fault, decode, encode
from mossrail_level_blockout import greybox
import mossrail_proc_ecology as ecology
import mossrail_proc_noise as noise
import mossrail_proc_structures as structures
import mossrail_proc_wfc as wfc

SCHEMA="mossrail.procedural-world/v1"
REPORT="mossrail.procedural-preview/v1"
NOISE=frozenset(("perlin","simplex","voronoi"))
STRUCTURE=frozenset(("cellular","bsp"))
FIELDS=frozenset(("schema","width","height","seed","tile_px","algorithm","options","walkable","ecology",
                  "spawn","goal","minimum_walkable","maximum_walkable"))
MOVES=((0,-1),(1,0),(0,1),(-1,0))


def need(condition,message,code="MR_PROC_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def integer(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def point(value,w,h):
    need(type(value) is list and len(value)==2 and integer(value[0],0,w-1) and integer(value[1],0,h-1),
         "Expected an in-range world cell.")
    return tuple(value)


def parse(raw):
    try:
        spec=decode(raw)
    except Fault:
        raise Fault("MR_PROC_SCHEMA","Expected strict UTF-8 procedural JSON.") from None
    need(type(spec) is dict and spec.keys()==FIELDS and spec["schema"]==SCHEMA,
         "Expected exact procedural-world v1 plan.")
    width,height=spec["width"],spec["height"]
    need(integer(width,1,128) and integer(height,1,128)
         and integer(spec["tile_px"],4,64) and integer(spec["seed"],0,2**32-1),
         "Invalid world dimensions, tile size, or seed.")
    alg=spec["algorithm"]
    need(type(alg) is str and alg in NOISE|STRUCTURE|{"wfc"} and type(spec["options"]) is dict,
         "Choose a supported algorithm and typed options.")
    walk=spec["walkable"]
    need(type(walk) is list and 1<=len(walk)<=8 and all(type(g) is str and len(g)==1 for g in walk)
         and len(set(walk))==len(walk),"Walkable symbols must be a unique list.")
    if alg=="wfc":
        candidates=spec["options"].get("tiles")
        need(type(candidates) is list and all(g in candidates for g in walk),
             "A walkable WFC symbol must be declared in tiles.")
    else:
        need(walk==["."],"Elevation and structure models use '.' as the walkable symbol.")
    need(integer(spec["minimum_walkable"],0,width*height)
         and integer(spec["maximum_walkable"],spec["minimum_walkable"],width*height),
         "Invalid inclusive walkable-cell budget.")
    for key in ("spawn","goal"):
        if spec[key] is not None:
            point(spec[key],width,height)
    return spec


def model(spec,seed):
    alg,width,height,opt=(spec[x] for x in ("algorithm","width","height","options"))
    if alg in NOISE:
        scalar=noise.generate(alg,width,height,seed,opt)
        return ["".join("." if value<700 else "#" for value in row) for row in scalar],scalar
    if alg in STRUCTURE:
        return structures.generate(alg,width,height,seed,opt),None
    return wfc.generate(width,height,seed,opt),None


def bake(tokens,walkable):
    return ["".join("." if ch in walkable else "#" for ch in row) for row in tokens]


def field_materials(tokens,scalar):
    if scalar is None:
        return [list(row) for row in tokens]
    # A reusable numeric texture field and biome/material assignments, not PNG art.
    return [[("water-edge" if v<300 else "soil" if v<550 else "grass" if v<700 else "stone")
             for v in row] for row in scalar]


def open_cell(rows,at):
    x,y=at
    return 0<=y<len(rows) and 0<=x<len(rows[0]) and rows[y][x]=="."


def explore(rows,start):
    if start is None or not open_cell(rows,start):
        return {},{}
    distance={start:0}
    previous={}
    q=deque((start,))
    while q:
        x,y=q.popleft()
        for dx,dy in MOVES:
            nxt=(x+dx,y+dy)
            if nxt not in distance and open_cell(rows,nxt):
                distance[nxt]=distance[(x,y)]+1
                previous[nxt]=(x,y)
                q.append(nxt)
    return distance,previous


def biggest(rows):
    seen=set()
    largest={}
    for y,row in enumerate(rows):
        for x,tile in enumerate(row):
            if tile=="." and (x,y) not in seen:
                component,_=explore(rows,(x,y))
                seen.update(component)
                if len(component)>len(largest):
                    largest=component
    return largest


def farthest(distances):
    return min(distances,key=lambda xy:(-distances[xy],xy[1],xy[0])) if distances else None


def route(rows,spec):
    start=tuple(spec["spawn"]) if spec["spawn"] is not None else None
    goal=tuple(spec["goal"]) if spec["goal"] is not None else None
    if start is None:
        start=farthest(explore(rows,goal)[0]) if goal is not None else farthest(biggest(rows))
    distances,prev=explore(rows,start)
    if goal is None:
        goal=farthest(distances)
    path=[]
    if goal is not None and goal in distances and goal!=start:
        cursor=goal
        path.append(list(cursor))
        while cursor!=start:
            cursor=prev[cursor]
            path.append(list(cursor))
        path.reverse()
    return {"spawn":list(start) if start is not None else None,"goal":list(goal) if goal is not None else None,
            "steps":len(path)-1 if path else None,"route":path,"reachable_cells":len(distances)},distances


def wfc_ok(tokens,spec):
    if spec["algorithm"]!="wfc":
        return True
    links={(row["from"],row["to"]) for row in spec["options"]["adjacency"]}
    links|={(b,a) for a,b in tuple(links)}
    width,height=spec["width"],spec["height"]
    return (all((tokens[y][x],tokens[y+dy][x+dx]) in links
                for y in range(height) for x in range(width) for dx,dy in ((1,0),(0,1))
                if x+dx<width and y+dy<height)
            and all(tokens[p["at"][1]][p["at"][0]]==p["tile"] for p in spec["options"]["fixed"]))


def preview(workspace,plan,region=None,variant=None):
    raw,_=workspace.read(plan,128*1024)
    spec=parse(raw)
    width,height,seed=(spec[k] for k in ("width","height","seed"))
    need((region is None)==(variant is None),"Supply --region and --variant together.")
    if region is not None:
        x,y,w,h=region
        need(integer(x,0,width-1) and integer(y,0,height-1) and integer(w,1,width-x)
             and integer(h,1,height-y) and integer(variant,0,2**32-1),
             "Selective region or variant seed is outside the world.")
    original,elevation=model(spec,seed)
    base_rows=bake(original,spec["walkable"])
    eco=ecology.generate(base_rows,seed,spec["ecology"])
    tokens,scalar,changes=original,elevation,None
    if region is not None:
        replacement,replacement_field=model(spec,variant)
        tokens=[row if not y<=i<y+h else row[:x]+replacement[i][x:x+w]+row[x+w:]
                for i,row in enumerate(original)]
        if elevation is not None:
            scalar=[row if not y<=i<y+h else row[:x]+replacement_field[i][x:x+w]+row[x+w:]
                    for i,row in enumerate(elevation)]
        outside=[]
        changed=0
        for j in range(height):
            for i in range(width):
                old=(original[j][i],elevation[j][i] if elevation is not None else None)
                new=(tokens[j][i],scalar[j][i] if scalar is not None else None)
                if x<=i<x+w and y<=j<y+h:
                    changed+=int(old!=new)
                else:
                    need(old==new,"Selective generation changed a protected cell.","MR_PROC_BOUNDARY")
                    outside.append(old)
        changes={"region":list(region),"variant_seed":variant,"changed_cells":changed,
                 "outside_cells":len(outside),"outside_sha256":sha256(encode(outside)).hexdigest()}
    rows=bake(tokens,spec["walkable"])
    walkable=sum(row.count(".") for row in rows)
    anchors=spec
    if region is not None:
        original_route,_=route(base_rows,spec)
        anchors={**spec,"spawn":original_route["spawn"],"goal":original_route["goal"]}
    path,reachable=route(rows,anchors)
    regions=biggest(rows)
    environment=eco["sites"]+eco["vegetation"]["placements"]
    # Preserve authored/seeded markers during regional editing; fail if a marker loses its route.
    ecology_connected=all(tuple(row["at"]) in reachable for row in environment)
    issues=[]
    if not path["route"]: issues.append("MR_PROC_NO_ROUTE")
    if not spec["minimum_walkable"]<=walkable<=spec["maximum_walkable"]: issues.append("MR_PROC_WALKABLE_RANGE")
    if not wfc_ok(tokens,spec): issues.append("MR_PROC_ADJACENCY")
    if not ecology_connected: issues.append("MR_PROC_SITE_UNREACHABLE")
    features={"spawn":path["spawn"] or [0,0],"goals":[{"id":"finish","at":path["goal"]}] if path["goal"] is not None else [],
              "volumes":[],"portals":[],"actors":[{"id":row["id"],"at":row["at"],
              "kind":"enemy" if row["kind"]=="encounter" else "resource"} for row in eco["sites"]]}
    stage=greybox({"rows":rows,"width":width,"height":height,"tile_px":spec["tile_px"],"placements":[]},features)
    material=field_materials(tokens,scalar)
    if scalar is not None:
        # Display-only biome markers; collision still uses the raw thresholded rows.
        mapping={"water-edge":("w","#557C86"),"soil":("s","#97836E"),
                 "grass":("v","#718B65"),"stone":("B","#3D4149")}
        canvas=stage["visual"]["map"]
        canvas["palette"]={**canvas["palette"],**{glyph:color for glyph,color in mapping.values()}}
        canvas["rows"]=["".join(mapping[material[y][x]][0] if c in ".#" else c for x,c in enumerate(row))
                        for y,row in enumerate(canvas["rows"])]
    return {"schema":REPORT,"algorithm":spec["algorithm"],"seed":seed,"plan_sha256":sha256(raw).hexdigest(),
            "passed":not issues,"validation":{"walkable_cells":walkable,"largest_component":len(regions),"issues":issues},
            "grid":{"width":width,"height":height,"tile_px":spec["tile_px"],"rows":rows,"tokens":tokens},
            "selective":changes,"route":path,"ecology":eco,"elevation":scalar,"materials":material,
            "distribution":dict(sorted(Counter(m for row in material for m in row).items())),
            "scene":stage}
