#!/usr/bin/env python3
"""Select pinned world pieces, rebase precisely, and prove actual native adapter output."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import stat
import subprocess
import sys
import tempfile

from PIL import Image
from asset_inventory import InventoryError, project_root
from mossrail_anchored_math import compose
from mossrail_anchored_projection import project
from mossrail_anchored_state import WorldState, scene_diff
from mossrail_anchored_store import WorldStore
from mossrail_document import Fault, decode, write_new
from scene_bundle_verify import promote

CAP=4*1024*1024


def need(ok,message):
    if not ok:raise Fault("MR_ANCHORED_RUN",message)


def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False,
                      separators=(",",":")).encode()+b"\n"


def read(path):
    with project_root(path.parent) as d:
        fd=os.open(path.name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=d)
        with os.fdopen(fd,"rb") as f:
            info=os.fstat(f.fileno())
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and 0<info.st_size<=CAP,
                 "Expected a bounded regular plan.")
            data=f.read(CAP+1)
            need(len(data)==info.st_size and os.fstat(f.fileno()).st_mtime_ns==info.st_mtime_ns,
                 "The plan changed while it was read.")
    return decode(data)


def fields(obj,required,optional=()):
    return type(obj) is dict and set(required)<=obj.keys()<=set(required)|set(optional)


def preflight(plan):
    need(fields(plan,{"version","steps"}) and type(plan["version"]) is int and plan["version"]==1 and
         type(plan["steps"]) is list and 1<=len(plan["steps"])<=24,"Expected a bounded world plan v1.")
    need(type(plan["steps"][0]) is dict and plan["steps"][0].get("type")=="load","Load a world first.")
    for step in plan["steps"]:
        need(type(step) is dict,"Invalid world step.")
        action=step.get("type")
        if action=="load":
            need(fields(step,{"type","active","origin"},{"transition"}) and type(step["active"]) is list
                 and 1<=len(step["active"])<=64 and type(step["origin"]) is list and len(step["origin"])==3,
                 "A load needs a bounded set of active instances and a XYZ rebase.")
            if "transition" in step:
                t=step["transition"]
                need(fields(t,{"ticks"}) and type(t["ticks"]) is int and 2<=t["ticks"]<=120,
                     "A crossfade requires 2–120 ticks.")
        elif action=="update":
            need(fields(step,{"type"},{"global","persistent"}) and len(step)>1,
                 "An update needs a global or persistent patch.")
        elif action=="restore":
            need(fields(step,{"type","snapshot"}),"A restore needs a partial snapshot.")
        else:
            need(action in ("save","inspect") and fields(step,{"type"}),"Unknown world step.")


def revision(scene,data):
    return hashlib.sha256(encode({"scene":scene,"state":data})).hexdigest()


def run(store,plan):
    preflight(plan)
    state=WorldState(store.manifest_sha256,store.global_state)
    seen=set()
    scene=None
    previous_fade=None
    rows=[]
    total=0
    for step in plan["steps"]:
        action=step["type"]
        if action=="load":
            tile=store.set_active(step["active"])
            current=compose(store.documents(),step["origin"])
            before={k:v for k,v in scene["nodes"].items()} if scene else {}
            if "transition" in step:
                need(scene is not None,"A transition needs an earlier loaded world.")
                previous_fade=(scene,current,step["transition"]["ticks"])
            scene=current
            seen.update(k for k,v in scene["nodes"].items() if v["persistent"])
            result={"tiles":tile,"diff":scene_diff(before,scene["nodes"]),
                    "origin":scene["origin"],"revision":revision(scene,state.inspect())}
            if "transition" in step:result["transition"]=step["transition"]
        elif action=="update":
            result=state.update(step.get("global",{}),step.get("persistent",{}),seen)
        elif action=="save":
            result=state.save()
        elif action=="restore":
            result=state.restore(step["snapshot"],seen)
        else:
            result={"scene":scene,"state":state.inspect(),"revision":revision(scene,state.inspect())}
        row={"type":action,"result":result}
        total+=len(encode(row))
        need(total<=CAP-4096,"World plan report exceeds output budget.")
        rows.append(row)
    return {"schema":"mossrail.anchored-world/v1","ok":True,"steps":rows,
            "final":{"scene":scene,"state":state.inspect()}},previous_fade


def subprocess_json(argv,input_data=None,multiple=False):
    p=subprocess.run(argv,input=input_data,capture_output=True,timeout=20)
    need(p.returncode==0 and 0<len(p.stdout)<=CAP,"A native world adapter did not pass verification.")
    return [decode(line) for line in p.stdout.splitlines()] if multiple else decode(p.stdout)


def render_space(engine,world):
    with tempfile.TemporaryDirectory(prefix="mossrail-anchored-native-") as td:
        path=Path(td)/"space.json"
        path.write_bytes(encode(world))
        answers=subprocess_json([engine,"workshop","session3d","--in",str(path)],
                                b'{"action":"idle","ticks":1,"frame":true}\n{"end":true}\n',True)
    need(len(answers)==3 and all(row.get("ok") is True for row in answers) and answers[0]["size"]==[320,180]
         and answers[1]["next_tick"]==1,"Native world raster is malformed.")
    indexes=base64.b64decode(answers[1]["indexed_frame"],validate=True)
    palette=[bytes(c) for c in answers[0]["palette"]]
    need(len(indexes)==320*180 and all(i<len(palette) for i in indexes),"Native palette indices are invalid.")
    return Image.frombytes("RGB",(320,180),b"".join(palette[i] for i in indexes)),answers[1]["state"]["tick"]


def png(image):
    to=io.BytesIO()
    image.save(to,format="PNG")
    return to.getvalue()


def native(engine,export,transition):
    with tempfile.TemporaryDirectory(prefix="mossrail-anchored-2d-") as td:
        path=Path(td)/"scene.json"
        path.write_bytes(encode(export["scene2d"]))
        flattened=subprocess_json([engine,"scene-graph","resolve",str(path)])
    raster,tick=render_space(engine,export["space3d"])
    visual=png(raster)
    meta={"scene2d":flattened,"space3d":{"size":[320,180],"tick":tick,
                                        "sha256":hashlib.sha256(visual).hexdigest()}}
    files={"space3d.png":visual}
    if transition is not None:
        before,after,ticks=transition
        old,_=render_space(engine,project(before)["space3d"])
        new,_=render_space(engine,project(after)["space3d"])
        fade=png(Image.blend(old,new,.5))
        files["transition-midpoint.png"]=fade
        meta["transition"]={"ticks":ticks,"weight":.5,"file":"transition-midpoint.png",
                            "sha256":hashlib.sha256(fade).hexdigest()}
    return meta,files


def publish(destination,files):
    with project_root(destination.parent) as root:
        name=".mossrail-anchored-"+secrets.token_hex(16)
        os.mkdir(name,0o700,dir_fd=root)
        directory=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=root)
        written=[]
        moved=False
        try:
            for key,data in files.items():
                write_new(directory,key,data)
                written.append(key)
            os.fsync(directory)
            promote(root,name,destination.name)
            moved=True
            os.fsync(root)
        finally:
            if not moved:
                for key in written:
                    try:os.unlink(key,dir_fd=directory)
                    except OSError:pass
                try:os.rmdir(name,dir_fd=root)
                except OSError:pass
            os.close(directory)


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--manifest",type=Path,required=True)
    p.add_argument("--plan",type=Path,required=True)
    p.add_argument("--engine",type=Path,help="Trusted local native executable for both render/resolve proofs")
    p.add_argument("--out",type=Path,help="New output directory")
    a=p.parse_args()
    try:
        report,transition=run(WorldStore(a.manifest),read(a.plan))
        export=project(report["final"]["scene"])
        files={"scene2d.json":encode(export["scene2d"]),"space3d.json":encode(export["space3d"])}
        if a.engine is not None:
            proof,images=native(str(a.engine.absolute()),export,transition)
            report["native"]=proof
            files.update(images)
        payload=encode(report)
        need(len(payload)<=CAP,"World report exceeds output byte budget.")
        if a.out is not None:
            files["report.json"]=payload
            publish(a.out,files)
        sys.stdout.buffer.write(payload)
    except (Fault,InventoryError,ValueError,ArithmeticError,TypeError,KeyError,OSError,subprocess.SubprocessError,RecursionError) as err:
        code=err.data.get("code","MR_ANCHORED_RUN") if isinstance(err,Fault) else getattr(err,"code","MR_ANCHORED_RUN")
        print(json.dumps({"ok":False,"diagnostic":code}),file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
