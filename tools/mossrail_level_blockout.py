"""Build a typed 2D greybox, measure it and replay explicit authored actions."""
from collections import Counter
import re

from mossrail_document import Fault, decode, sha
from mossrail_level_blockout_features import validate
from mossrail_level_blockout_grid import assemble
from mossrail_level_blockout_routes import analyze
from mossrail_level_blockout_sim import simulate
from mossrail_level_check import free, sight_blocker

SCHEMA = "mossrail.level-blockout/v1"
REPORT = "mossrail.level-blockout-report/v1"
KEYS = frozenset(("schema","title","grid","features","clearance","sight","actions"))
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
MARKS={"trigger":"T","safe":"S","encounter":"E","secret":"?","checkpoint":"C"}
PALETTE={".":"#686E78","#":"#30343C","T":"#A1B0D6","S":"#7AA487","E":"#BC826E",
         "?":"#AA86B3","C":"#DBAF71","a":"#6DBBCD","P":"#6DBBCD","x":"#C86E72","r":"#D1C185",
         "@":"#DAE9FF","G":"#F5C76D"}


def need(condition,message,code="MR_BLOCKOUT_SCHEMA"):
    if not condition:
        raise Fault(code,message)


def visible_pairs(rows,raw):
    need(type(raw) is list and len(raw)<=64,"Expected at most 64 sight checks.")
    seen=set()
    metrics=[]
    for row in raw:
        need(type(row) is dict and row.keys()=={"id","from","to","visible"}
             and type(row["id"]) is str and ID.fullmatch(row["id"]) and row["id"] not in seen
             and type(row["visible"]) is bool,"Expected unique sight-check names and boolean expectation.")
        seen.add(row["id"])
        for key in ("from","to"):
            at=row[key]
            need(type(at) is list and len(at)==2 and all(type(x) is int for x in at),
                 "Sight endpoints must be integer cells.")
            need(free(rows,at),"Sight endpoints must be on walkable cells.","MR_BLOCKOUT_GEOMETRY")
        obstacle=sight_blocker(rows,row["from"],row["to"])
        metrics.append({"id":row["id"],"from":row["from"],"to":row["to"],
                        "visible":obstacle is None,"expected":row["visible"],"blocker":obstacle,
                        "passed":(obstacle is None)==row["visible"]})
    return metrics


def density(grid,features):
    result=[]
    actors=features["actors"]
    for vol in features["volumes"]:
        x,y,w,h=vol["rect"]
        inside=[actor for actor in actors if x<=actor["at"][0]<x+w and y<=actor["at"][1]<y+h]
        walkable=sum(grid["rows"][row][x:x+w].count(".") for row in range(y,y+h))
        counts=Counter(actor["kind"] for actor in inside)
        result.append({"id":vol["id"],"kind":vol["kind"],"area_cells":w*h,
                       "walkable_cells":walkable,"enemies":counts["enemy"],"resources":counts["resource"]})
    totals=Counter(actor["kind"] for actor in actors)
    return {"enemies":totals["enemy"],"resources":totals["resource"],"volumes":result}


def greybox(grid,features):
    """Emit regular native/Editor scene v1 geometry; not a production art asset."""
    cells=[list(row) for row in grid["rows"]]
    refs=[]
    display=min(grid["tile_px"],16)
    mark_order=("safe","trigger","encounter","secret","checkpoint")
    def position(x,y):
        return [(x+.5)*display,(y+.5)*display]
    def node(label,x,y):
        refs.append({"id":label,"parent":None,"local":{"position":position(x,y)}})
    for place in grid["placements"]:
        node("module:"+str(len(refs))+":"+place["module"],place["x"],place["y"])
    for kind in mark_order:
        for volume in features["volumes"]:
            if volume["kind"]!=kind:
                continue
            x,y,w,h=volume["rect"]
            for r in range(y,y+h):
                for c in range(x,x+w):
                    if grid["rows"][r][c]==".":
                        cells[r][c]=MARKS[kind]
            node("volume:"+volume["id"],x,y)
    def marker(at,glyph,label):
        x,y=at
        cells[y][x]=glyph
        node(label,x,y)
    for actor in features["actors"]:
        marker(actor["at"],"x" if actor["kind"]=="enemy" else "r","actor:"+actor["id"])
    for portal in features["portals"]:
        marker(portal["from"],"P","portal-from:"+portal["id"])
        marker(portal["to"],"a","portal-to:"+portal["id"])
    marker(features["spawn"],"@","spawn")
    for goal in features["goals"]:
        marker(goal["at"],"G","goal:"+goal["id"])
    # Scene v1 limits nodes to 16384; markers are derived, not authoritative data.
    need(len(refs)<=16384,"Greybox exceeds the native node budget.","MR_BLOCKOUT_GEOMETRY")
    w,h=grid["width"]*display,grid["height"]*display
    return {"version":1,"nodes":refs,"visual":{
        "camera":{"x":w/2,"y":h/2,"width":w,"height":h},
        "map":{"tile":display,"rows":["".join(row) for row in cells],"palette":PALETTE}}}


def report(workspace,spec):
    data,_=workspace.read(spec,256*1024)
    try:
        doc=decode(data)
    except Fault:
        raise Fault("MR_BLOCKOUT_SCHEMA","Expected strict UTF-8 blockout JSON.") from None
    need(type(doc) is dict and doc.keys()==KEYS and doc["schema"]==SCHEMA,
         "Expected level-blockout v1 with all required sections.")
    title=doc["title"]
    need(type(title) is str and 1<=len(title)<=128 and title.strip()
         and all(ord(c)>=32 and not 127<=ord(c)<=159 and not 0xD800<=ord(c)<=0xDFFF for c in title),
         "Expected an ordinary title of up to 128 characters.")
    clearance=doc["clearance"]
    need(type(clearance) is int and 1<=clearance<=3,"Body clearance must be 1..3 cells.")
    grid=assemble(doc["grid"])
    features=validate(grid["rows"],doc["features"])
    sight=visible_pairs(grid["rows"],doc["sight"])
    routes=analyze(grid,features,clearance)
    replay=simulate(grid,features,doc["actions"],clearance)
    reached=set(replay["goals_reached"])
    replay_ok=not doc["actions"] or all(row["id"] in reached for row in features["goals"])
    passed=replay_ok and all(row["reachable"] for row in routes["goals"]) and all(row["passed"] for row in sight)
    scene=greybox(grid,features)
    return {"schema":REPORT,"title":title,"source_sha256":sha(data),"passed":passed,
            "grid":grid,"features":features,"routes":routes,"sight":sight,"replay":replay,
            "replay_goal_gate":replay_ok,"distribution":density(grid,features),"scene":scene}
