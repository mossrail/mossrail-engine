"""Deterministic screen-error cut over authored, hash-pinned geometry pages."""

from collections import Counter
import heapq
import math
import re

from mossrail_document import address, fail

MAX_NODES = 1024
MAX_CHILDREN = 16
MAX_DEPTH = 48
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_BUDGET = 256 * 1024 * 1024
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')
HASH = re.compile(r'[a-f0-9]{64}\Z')


def need(ok, message, code="MR_VIRTUAL_GEOMETRY", **detail):
    if not ok:
        fail(code, message, **detail)


def ident(x):
    return type(x) is str and IDENTIFIER.fullmatch(x) is not None


def numeric(x, lo, hi):
    return type(x) in (int,float) and lo <= x <= hi


def integer(x, lo, hi):
    return type(x) is int and lo <= x <= hi


def vec3(v, bound):
    need(type(v) is list and len(v) == 3 and all(numeric(x,-bound,bound) for x in v),
         "Expected a finite bounded XYZ vector.")
    return tuple(v)


def ids(list_, lo, hi):
    need(type(list_) is list and lo <= len(list_) <= hi and all(ident(x) for x in list_)
         and len(list_) == len(set(list_)), "Expected a bounded distinct hierarchy ID list.")
    return sorted(list_)


def check_hierarchy(hierarchy):
    need(type(hierarchy) is dict and hierarchy.keys() == {"roots","nodes"} and
         type(hierarchy["nodes"]) is list and 1 <= len(hierarchy["nodes"]) <= MAX_NODES,
         "Invalid bounded page hierarchy.")
    roots = ids(hierarchy["roots"],1,MAX_NODES)
    table, pages = {}, {}
    for n in hierarchy["nodes"]:
        need(type(n) is dict and n.keys() == {"id","center","radius","error","children","page"} and
             ident(n["id"]) and n["id"] not in table and numeric(n["radius"],0,1e7) and numeric(n["error"],0,1e7),
             "Invalid or duplicate hierarchy node.")
        p = n["page"]
        need(type(p) is dict and p.keys() == {"path","sha256","bytes"} and type(p["path"]) is str and
             type(p["sha256"]) is str and HASH.fullmatch(p["sha256"]) and integer(p["bytes"],1,MAX_PAGE_BYTES),
             "Invalid pinned page descriptor.")
        name = p["path"]
        address(name)
        need(name not in pages or p == pages[name], "The same page path has contradictory byte pins.")
        pages[name] = dict(p)
        table[n["id"]] = {"center":vec3(n["center"],1e7),"radius":n["radius"],"error":n["error"],
                          "children":ids(n["children"],0,MAX_CHILDREN),"page":name}

    owners = {}
    for key, n in table.items():
        for child in n["children"]:
            need(child in table and child != key and child not in owners, "Hierarchy requires known, singly owned children.")
            owners[child] = key
            c = table[child]
            d = math.dist(n["center"],c["center"])
            need(c["error"] < n["error"], "Child geometric error must strictly decrease.")
            need(d + c["radius"] <= n["radius"] + math.ulp(float(n["radius"])) * 4,
                 "Child sphere exceeds its parent sphere.")
    need(set(roots) == table.keys() - owners.keys(), "Declared roots do not match the hierarchy.")
    seen, todo, leaves = set(), [(i,1) for i in roots], 0
    while todo:
        key, depth = todo.pop()
        need(key not in seen and depth <= MAX_DEPTH, "Hierarchy is cyclic or exceeds its depth budget.")
        seen.add(key)
        children = table[key]["children"]
        if not children:
            leaves += 1
        todo.extend((child,depth+1) for child in children)
    need(seen == table.keys(), "Hierarchy contains a disconnected cycle or orphan.")
    return roots,table,pages,leaves


def screens(table, view):
    need(type(view) is dict and view.keys() == {"eye","forward","near","fov_y","viewport_height","max_error_px"} and
         numeric(view["near"],.0001,1e7) and numeric(view["fov_y"],1,179) and
         integer(view["viewport_height"],1,8192) and numeric(view["max_error_px"],0,32768),
         "Invalid perspective or screen-error target.")
    eye, forward = vec3(view["eye"],1e7), vec3(view["forward"],1)
    magnitude = math.hypot(*forward)
    need(magnitude >= 1e-8, "Camera requires a nonzero direction.")
    forward = tuple(v/magnitude for v in forward)
    scalar = .5 * view["viewport_height"] / math.tan(math.radians(view["fov_y"]) / 2)
    out = {}
    for key,node in table.items():
        depth = math.fsum((p-q)*f for p,q,f in zip(node["center"],eye,forward))
        out[key] = scalar * node["error"] / max(view["near"], depth-node["radius"])
    return out


def select(hierarchy, view, budget_bytes):
    """Refine full sibling groups atomically, using exact page-reference byte accounting."""
    need(integer(budget_bytes,1,MAX_BUDGET), "Invalid geometry page budget.")
    roots,table,pages,leaf_count = check_hierarchy(hierarchy)
    px = screens(table,view)
    threshold = view["max_error_px"]
    chosen = set(roots)
    refs = Counter(table[i]["page"] for i in roots)
    used = sum(pages[p]["bytes"] for p in refs)
    need(used <= budget_bytes, "The coarsest complete root cut exceeds the page-byte budget.",
         "MR_VIRTUAL_GEOMETRY_BUDGET", minimum_bytes=used)

    todo, deferred = [], []
    def offer(i):
        if table[i]["children"] and px[i] > threshold:
            heapq.heappush(todo,(-px[i],i))
    for id_ in roots:
        offer(id_)
    refined = []
    while todo:
        priority, i = heapq.heappop(todo)
        parent = table[i]
        additions = Counter(table[k]["page"] for k in parent["children"])
        additions[parent["page"]] -= 1
        candidate = used + sum(pages[p]["bytes"] * (int(refs[p]+n>0)-int(refs[p]>0)) for p,n in additions.items())
        if candidate > budget_bytes:
            deferred.append((priority,i))
            continue
        chosen.remove(i)
        chosen.update(parent["children"])
        refs.update(additions)
        used = candidate
        refined.append(i)
        for child in parent["children"]:
            offer(child)
        # A previous split may now fit because of reclaimed bytes or a shared page.
        for item in deferred:
            heapq.heappush(todo,item)
        deferred.clear()

    ordered, stack = [], list(reversed(roots))
    while stack:
        k = stack.pop()
        if k in chosen:
            ordered.append(k)
        else:
            stack.extend(reversed(table[k]["children"]))
    return {"schema":"mossrail.render3d.virtual-cut/v1", "cut":[{"id":i,"page":table[i]["page"],
             "projected_error_px":px[i]} for i in ordered], "pins":[pages[p] for p in sorted(refs) if refs[p]>0],
            "bytes":used, "budget_bytes":budget_bytes, "refined":refined,
            "covered_leaves":leaf_count, "budget_blocked":sorted(i for _,i in deferred),
            "terminal_over_target":[i for i in ordered if not table[i]["children"] and px[i]>threshold]}
