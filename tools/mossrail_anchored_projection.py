"""Stage one anchor-local world snapshot for the two existing native adapters."""
import math
import re

from mossrail_document import Fault

CODE = "MR_ANCHORED_PROJECTION"
MAX_2D = 1_000_000_000
MAX_3D = 100
MAX_BOXES = 128
MAX_NODES = 16_384
MAX_VOLUMES = 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
# These technical swatches are copied from fixtures/workshop/scene-space-terrace.json.
PALETTE = ("#8cb4b2","#85635e","#aa8666","#d9ba89","#517b74","#6c9c78",
           "#9eac80","#6f5137","#eedaa4")
PLAYER_HALF = .30
PLAYER_HEIGHT = 1.20


def need(ok,message):
    if not ok:
        raise Fault(CODE,message)


def name(value):
    return type(value) is str and len(value)<=128 and ID.fullmatch(value) is not None


def xyz(value,limit):
    need(type(value) is list and len(value)==3 and
         all(type(n) in (int,float) and -limit<=n<=limit for n in value),
         "Expected finite anchor-local XYZ inside the native coordinate bounds.")
    return [0 if n==0 else n for n in value]


def authored_bounds(items,limit,max_items):
    need(type(items) is list and len(items)<=max_items,"Too many authored boxes or volumes for projection.")
    bounds = {}
    for item in items:
        need(type(item)is dict and item.keys()=={"id","min","max"} and name(item["id"])
             and item["id"] not in bounds,"Invalid or duplicate qualified projection bound ID.")
        low,high = xyz(item["min"],limit),xyz(item["max"],limit)
        need(all(a<b for a,b in zip(low,high)),"Projected boxes and volumes must retain positive extents.")
        bounds[item["id"]] = {"id":item["id"],"min":low,"max":high}
    return [bounds[key] for key in sorted(bounds)]


def spawn_for(boxes):
    # Same strict overlap convention (touching does not penetrate) and body
    # half/height as the native Space3D defaults.
    def blocks(foot,box):
        lo,hi = (-PLAYER_HALF,foot,-PLAYER_HALF),(PLAYER_HALF,foot+PLAYER_HEIGHT,PLAYER_HALF)
        return all(not (b<=c+1e-8 or d<=a+1e-8)
                   for a,b,c,d in zip(lo,hi,box["min"],box["max"]))

    default=2
    if not any(blocks(default,box) for box in boxes):
        return [0,default,0]
    for height in sorted({box["max"][1] for box in boxes if default<box["max"][1]<=MAX_3D}):
        if not any(blocks(height,box) for box in boxes):
            return [0,height,0]
    raise Fault(CODE,"Could not place a technical test pawn outside authored boxes.")


def projection_nodes(raw):
    need(type(raw)is dict and len(raw)<=MAX_NODES,"Expected a bounded projection node inventory.")
    normalized = {}
    for key,row in raw.items():
        need(name(key) and type(row)is dict and {"kind","position","parent","local"} <= row.keys()
             and row["kind"] in ("2d","3d") and (row["parent"] is None or name(row["parent"])),
             "Invalid native projection node record.")
        normalized[key] = {"kind":row["kind"],"position":xyz(row["position"],MAX_2D),
                           "local":xyz(row["local"],MAX_2D),"parent":row["parent"]}

    marked = set()
    for key in normalized:
        chain = set()
        cursor = key
        while cursor is not None and cursor not in marked:
            need(cursor in normalized,"Projection refers to a node outside the loaded snapshot.")
            need(cursor not in chain,"Projection contains a parent cycle.")
            chain.add(cursor)
            cursor = normalized[cursor]["parent"]
        marked.update(chain)

    nodes = []
    for key,row in sorted(normalized.items()):
        if row["kind"]!="2d":
            continue
        parent = row["parent"]
        at = row["position"]
        if parent is not None and normalized[parent]["kind"]=="2d":
            local = row["local"]
            origin = normalized[parent]["position"]
            need(all(math.isclose(origin[axis]+local[axis],at[axis],rel_tol=0,abs_tol=2e-7)
                     for axis in (0,2)),"Parent-local X/Z is inconsistent with the rebased 2D position.")
        else:
            # Space3D parent transforms cannot nest inside the 2D node graph.
            # The separate source/world report still retains the true parent.
            parent,local=None,at
        nodes.append({"id":key,"parent":parent,
                      "local":{"position":[local[0],local[2]],"rotation_degrees":0,"scale":[1,1]}})
    return nodes


def project(snapshot):
    """Return detached native SceneGraph v1 and Space3D v1 documents."""
    need(type(snapshot)is dict and {"nodes","boxes","volumes"}<=snapshot.keys(),"Invalid world projection snapshot.")
    nodes=projection_nodes(snapshot["nodes"])
    authored_bounds(snapshot["volumes"],MAX_2D,MAX_VOLUMES)
    authored = authored_bounds(snapshot["boxes"],MAX_3D,MAX_BOXES)
    boxes = [{**box,"material":"wood","solid":True} for box in authored]
    if not boxes:
        boxes=[{"id":"$projection-floor","min":[-8,-.5,-8],"max":[8,0,8],"material":"floor","solid":True}]
    world = {
        "version":1,"ticks":120,"sky":0,"palette":list(PALETTE),
        "materials":{"wood":[1,2,3],"floor":[4,5,6]},
        "camera":{"projection":"perspective","distance":6,"pitch":35,"yaw":0},
        "player":{"at":spawn_for(boxes),"material":"wood","half":PLAYER_HALF,"height":PLAYER_HEIGHT},
        "boxes":boxes,
    }
    return {"scene2d":{"version":1,"nodes":nodes},"space3d":world}
