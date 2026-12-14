#!/usr/bin/env python3
"""Drive virtual cameras against the same native 3D simulation and compose its views."""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import selectors
import secrets
import stat
import subprocess
import sys

from asset_inventory import InventoryError, project_root
from mossrail_camera_composite import compose
from mossrail_camera_director import Director
from mossrail_document import Fault, decode, write_new
from scene_bundle_verify import promote

MAX_FILE=2*1024*1024
MAX_LINE=2*1024*1024
NATIVE_LIMIT=360
CAPTURES=24
CHANNEL=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,31}\Z")


def need(yes,message):
    if not yes:
        raise Fault("MR_CAMERA_RUN",message)


def raw(path):
    with project_root(path.parent) as parent:
        fd=os.open(path.name,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,dir_fd=parent)
        with os.fdopen(fd,"rb") as source:
            info=os.fstat(source.fileno())
            need(stat.S_ISREG(info.st_mode) and 0<info.st_size<=MAX_FILE,
                 "Expected a bounded regular input.")
            b=source.read(MAX_FILE+1)
            need(len(b)==info.st_size,"The input changed while it was read.")
    return decode(b)


def check(profile):
    need(type(profile) is dict and set(profile)=={"version","cameras","input","layout","capture"}
         and type(profile["version"]) is int and profile["version"]==1,
         "Expected camera run profile v1.")
    rows=profile["input"]
    need(type(rows) is list and 1<=len(rows)<=NATIVE_LIMIT,"Expected an ordered input track.")
    commands=[]
    for row in rows:
        need(type(row) is dict and {"action","ticks"}<=row.keys()<={"action","ticks","turn","jump"}
             and type(row["ticks"]) is int and 1<=row["ticks"]<=NATIVE_LIMIT
             and type(row["action"]) is str and row["action"] not in ("camera-view","end"),
             "Invalid native input interval.")
        need(len(commands)+row["ticks"]<=NATIVE_LIMIT,"Camera run exceeds the tick limit.")
        inp={k:v for k,v in row.items() if k!="ticks"}
        commands.extend([{**inp,"ticks":1,"frame":False}]*row["ticks"])
    valid=profile["capture"]
    need(type(valid) is list and 1<=len(valid)<=CAPTURES
         and all(type(n) is int and 0<=n<len(commands) for n in valid)
         and len(set(valid))==len(valid),"Expected distinct in-range capture ticks.")
    layout=profile["layout"]
    need(type(layout) is list and 1<=len(layout)<=16,"Expected a bounded view layout.")
    channels=set()
    for item in layout:
        need(type(item) is dict and set(item)=={"channel","x","y","w","h"} and
             type(item["channel"]) is str and CHANNEL.fullmatch(item["channel"]),
             "Expected a safe native channel name and one rectangle.")
        channels.add(item["channel"])
    need(len(channels)<=8,"Too many camera channels.")
    return commands,set(valid),layout,sorted(channels)


def emit(stream,request):
    stream.stdin.write(json.dumps(request,allow_nan=False,separators=(",",":")).encode()+b"\n")
    stream.stdin.flush()


def pull(proc):
    with selectors.DefaultSelector() as select:
        select.register(proc.stdout,selectors.EVENT_READ)
        need(bool(select.select(timeout=12)),"The native camera session did not respond.")
        line=proc.stdout.readline(MAX_LINE+1)
    need(bool(line) and len(line)<=MAX_LINE and line.endswith(b"\n"),"The native camera response is invalid.")
    result=decode(line)
    need(type(result) is dict and result.get("ok") is True,"The native engine rejected this camera run.")
    return result


def png(image):
    out=io.BytesIO()
    image.save(out,format="PNG",compress_level=6)
    return out.getvalue()


def blob(directory,name,data):
    write_new(directory,name,data)
    return hashlib.sha256(data).hexdigest()


def execute(engine,world,profile):
    commands,requested,layout,channels=check(profile)
    source=raw(world)
    need(type(source) is dict and type(source.get("boxes")) is list,"Expected native Space3D world geometry.")
    director=Director({"version":1,"cameras":profile["cameras"]})
    timeline=[]; captures=[]; files={}
    with subprocess.Popen([str(engine),"workshop","session3d","--in",str(world)],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as native:
        try:
            first=pull(native)
            need(first.get("size")==[320,180] and first.get("dimension")==3 and
                 type(first.get("max_ticks")) is int and len(commands)<first["max_ticks"],
                 "The input track must leave at least one native tick available for observation.")
            palette=first.get("palette")
            for frame,command in enumerate(commands):
                emit(native,command)
                step=pull(native)
                state=step.get("state")
                need(type(state) is dict and state.get("tick")==frame and step.get("next_tick")==frame+1 and
                     not state.get("outside_world") and not step.get("complete"),
                     "The native player left the camera run envelope.")
                cameras=director.step(frame,state["position"],state["yaw"],source["boxes"])
                decision=director.inspect() if hasattr(director,"inspect") else {}
                timeline.append({"frame":frame,"position":state["position"],"yaw":state["yaw"],
                                 "cameras":cameras,"decision":decision})
                if frame not in requested:
                    continue
                rasters={}; views={}
                for channel in channels:
                    need(channel in cameras,"A captured layout channel lacks an active camera.")
                    emit(native,{"action":"camera-view","camera_view":cameras[channel]})
                    view=pull(native)
                    need(view.get("next_tick")==frame+1,"A camera observation advanced gameplay.")
                    pixels=base64.b64decode(view["indexed_frame"],validate=True)
                    need(len(pixels)==320*180,"Native camera raster dimensions do not match.")
                    rasters[channel]=pixels
                    name=f"capture-{frame:04}-{channel}.png"
                    data=png(compose({channel:pixels},palette,[{"channel":channel,"x":0,"y":0,"w":320,"h":180}]))
                    files[name]=data
                    views[channel]={"file":name,"sha256":hashlib.sha256(data).hexdigest()}
                name=f"capture-{frame:04}.png"
                data=png(compose(rasters,palette,layout))
                files[name]=data
                captures.append({"frame":frame,"composite":name,"sha256":hashlib.sha256(data).hexdigest(),"views":views})
            emit(native,{"end":True})
            end=pull(native)
            need(end.get("end") is True and end.get("tick")==len(commands),"The final native clock does not match.")
            native.stdin.close()
            need(native.wait(timeout=12)==0,"The native camera session exited with an error.")
        finally:
            if native.poll() is None:
                native.kill()
    return {"schema":"mossrail.camera-run/v1","size":[320,180],"ticks":len(commands),
            "timeline":timeline,"captures":captures},files


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    for name in ("engine","world","profile","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    try:
        report,files=execute(a.engine.absolute(),a.world.absolute(),raw(a.profile))
        # Only create the output after every tick and raster passed validation.
        with project_root(a.out.parent) as parent:
            need(a.out.name not in ("", ".", "..") and "/" not in a.out.name,"Invalid output directory name.")
            stage=".mossrail-camera-"+secrets.token_hex(16)
            os.mkdir(stage,mode=0o700,dir_fd=parent)
            directory=os.open(stage,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent)
            created=[]
            try:
                for name,data in files.items():
                    blob(directory,name,data)
                    created.append(name)
                blob(directory,"report.json",json.dumps(report,ensure_ascii=False,sort_keys=True,
                                                       allow_nan=False,separators=(",",":")).encode()+b"\n")
                created.append("report.json")
                os.fsync(directory)
                promote(parent,stage,a.out.name)
                os.fsync(parent)
            except BaseException:
                for name in created:
                    try:os.unlink(name,dir_fd=directory)
                    except FileNotFoundError:pass
                try:os.rmdir(stage,dir_fd=parent)
                except OSError:pass
                raise
            finally:
                os.close(directory)
        print(json.dumps({"ok":True,"ticks":report["ticks"],"captures":len(report["captures"])}))
    except (Fault,InventoryError,OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as error:
        code=getattr(error,"code","MR_CAMERA_RUN")
        print(json.dumps({"ok":False,"diagnostic":code}),file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
