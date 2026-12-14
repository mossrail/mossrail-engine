"""Read-only pinned indexed mesh pages, with budgeted LOD residency and atomic CAS."""
from copy import deepcopy
from hashlib import sha256
import os
import re
from threading import RLock

from asset_inventory import InventoryError, descend, file_fd
from mossrail_document import address, decode, encode, fail

MAX_PAGE = 512*1024
MAX_BUDGET = 4*1024**2
PIN = re.compile(r"[a-f0-9]{64}\Z")
ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")


def need(ok, code, message):
    if not ok:
        fail("MR_MESH_STREAM_"+code,message)


def geometry(raw):
    item=decode(raw)
    need(type(item) is dict and item.keys()=={"schema","vertices","triangles"} and
         item["schema"]=="mossrail.mesh-page/v1","GEOMETRY","Invalid indexed mesh page.")
    verts,tris=item["vertices"],item["triangles"]
    need(type(verts) is list and 3<=len(verts)<=8192 and type(tris) is list and
         1<=len(tris)<=12000,"GEOMETRY","Page exceeds its vertex or triangle budget.")
    need(all(type(v) is list and len(v)==3 and
             all(type(x) in (int,float) and -1e6<=x<=1e6 for x in v) for v in verts),
         "GEOMETRY","Invalid page coordinates.")
    need(all(type(t) is list and len(t)==3 and all(type(i) is int and 0<=i<len(verts) for i in t)
             and len(set(t))==3 for t in tris),"GEOMETRY","Invalid page triangle indices.")
    return item


class Stream:
    """Caller holds a live, read-only Workspace; loaded immutable pins can be shared."""
    def __init__(self, workspace, spec):
        need(type(spec) is dict and spec.keys()=={"pages","meshes","budget_bytes","steps"},
             "SCHEMA","Expected an exact mesh stream plan.")
        pages,meshes,budget=(spec[k] for k in ("pages","meshes","budget_bytes"))
        need(type(budget) is int and 1<=budget<=MAX_BUDGET and
             type(pages) is list and 1<=len(pages)<=64 and type(meshes) is list and
             1<=len(meshes)<=32,"LIMIT","Plan exceeds descriptor or byte limits.")
        self._pages={}; self._meshes={}; paths=set()
        for p in pages:
            need(type(p) is dict and p.keys()=={"sha256","path","bytes"} and
                 type(p["sha256"]) is str and PIN.fullmatch(p["sha256"]) and
                 p["sha256"] not in self._pages and type(p["path"]) is str and
                 p["path"].endswith(".json") and p["path"] not in paths and
                 type(p["bytes"]) is int and 1<=p["bytes"]<=MAX_PAGE,
                 "SCHEMA","Page requires a unique content pin and bounded path and size.")
            parts=tuple(address(p["path"]))
            paths.add(p["path"])
            self._pages[p["sha256"]]=(parts,p["bytes"])
        for m in meshes:
            need(type(m) is dict and m.keys()=={"id","levels"} and type(m["id"]) is str and
                 ID.fullmatch(m["id"]) and m["id"] not in self._meshes and
                 type(m["levels"]) is list and 1<=len(m["levels"])<=4 and
                 all(type(p) is str and p in self._pages for p in m["levels"]) and
                 len(set(m["levels"]))==len(m["levels"]),
                 "SCHEMA","Mesh levels require unique known page pins in detail order.")
            self._meshes[m["id"]]=tuple(m["levels"])
        need(type(spec["steps"]) is list and 1<=len(spec["steps"])<=64,
             "LIMIT","Expected one to 64 steps.")
        for step in spec["steps"]:
            self._validate(step)
        self._root=workspace; self._budget=budget; self._epoch=0
        self._plan=sha256(encode(spec)).hexdigest()
        self._lock=RLock(); self._active={}; self._resident={}

    def _validate(self,ids):
        need(type(ids) is list and len(ids)<=32 and
             all(type(i) is str and i in self._meshes for i in ids) and len(set(ids))==len(ids),
             "SCHEMA","Expected ordered and unique known mesh IDs.")

    def _read(self,pin):
        parts,size=self._pages[pin]
        entered=False
        try:
            with descend(self._root.root,parts[:-1]) as folder, file_fd(folder,parts[-1]) as (fd,info):
                entered=True
                need(info.st_size==size,"PIN","Declared page byte size differs from filesystem.")
                with os.fdopen(os.dup(fd),"rb") as f:
                    raw=f.read(size+1)
                need(len(raw)==size and sha256(raw).hexdigest()==pin,"PIN","Mesh page content differs.")
                return geometry(raw)
        except FileNotFoundError:
            need(not entered,"PATH","Mesh page disappeared during verification.")
            return None
        except (OSError,InventoryError):
            fail("MR_MESH_STREAM_PATH","Cannot safely read the pinned mesh page.")

    def snapshot(self):
        with self._lock:
            state={"plan_sha256":self._plan,"epoch":self._epoch,"budget_bytes":self._budget,
                   "active":deepcopy(self._active),"resident":sorted(self._resident),
                   "resident_bytes":sum(self._pages[k][1] for k in self._resident)}
            return {**state,"revision":sha256(encode(state)).hexdigest()}

    def step(self,ids,expected_revision):
        self._validate(ids)
        with self._lock:
            need(expected_revision==self.snapshot()["revision"],"STALE","Mesh snapshot revision changed.")
            active={}; resident={}; missing=set(); loaded=[]; reused=[]; skipped=0; used=0
            for mesh in ids:
                reasons=[]
                for level,pin in enumerate(self._meshes[mesh]):
                    size=self._pages[pin][1]
                    if pin not in resident and used+size>self._budget:
                        skipped+=1; reasons.append("budget"); continue
                    if pin in resident:
                        page=resident[pin]
                    elif pin in self._resident:
                        page=self._resident[pin]; reused.append(pin)
                    else:
                        if pin in missing:
                            reasons.append("missing"); continue
                        page=self._read(pin)
                        if page is None:
                            missing.add(pin); reasons.append("missing"); continue
                        loaded.append(pin)
                    if pin not in resident:
                        resident[pin]=page; used+=size
                    active[mesh]={"pin":pin,"level":level,"fallback_reasons":reasons,
                                  "triangles":len(page["triangles"])}
                    break
                else:
                    active[mesh]={"pin":None,"level":None,"fallback_reasons":reasons,"triangles":0}
            evicted=sorted(self._resident.keys()-resident.keys())
            self._active,self._resident=active,resident
            self._epoch+=1
            return {**self.snapshot(),"loaded":loaded,"reused":reused,"evicted":evicted,
                    "budget_skips":skipped,"missing":sorted(missing)}

    def geometry(self,mesh_id):
        with self._lock:
            chosen=self._active.get(mesh_id)
            return deepcopy(self._resident[chosen["pin"]]) if chosen and chosen["pin"] else None


def run(root,spec):
    stream=Stream(root,spec)
    result=[]
    revision=stream.snapshot()["revision"]
    for request in spec["steps"]:
        step=stream.step(request,revision)
        result.append(step)
        revision=step["revision"]
    return stream,result
