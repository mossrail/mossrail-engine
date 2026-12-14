"""Bounded genre starters: catalog, deterministic replay and actual engine adapters."""
from copy import deepcopy
import base64
from hashlib import sha256
from importlib import import_module
import json
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import tempfile
from threading import Lock,Thread

from mossrail_document import Fault,decode,encode,fail,write_new

VERSION="mossrail.genre/v1"
MODULES={"2d":"mossrail_genres_2d","3d-action":"mossrail_genres_3d_action",
         "3d-world":"mossrail_genres_3d_world","strategy":"mossrail_genres_strategy",
         "vehicles":"mossrail_genres_vehicles","multiplayer":"mossrail_genres_multi"}
NATIVE={"platformer":"Plataforma","topdown-rpg":"RPG top-down","roguelike":"Roguelike"}
SLUG=re.compile(r"[a-z][a-z0-9-]{0,63}\Z")
MAX_ACTIONS=256
MAX_FRAME=64*1024
END={"playing","won","lost","draw"}
NATIVE_MOVES={"n","s","e","w","jump","idle"}


def need(value,code,message):
    if not value:
        fail("MR_GENRE_"+code,message)


def ordered():
    entries={k:("native",{"name":name,"actions":[],"help":["Use native project input."],"demo":[]},None)
             for k,name in NATIVE.items()}
    for family,module in MODULES.items():
        owner=import_module(module)
        for slug,record in owner.TEMPLATES.items():
            need(type(slug) is str and SLUG.fullmatch(slug) and slug not in entries and
                 type(record) is dict and {"name","help","actions","demo"}<=record.keys() and
                 type(record["name"]) is str and type(record["actions"]) is list and
                 all(type(k) is str and SLUG.fullmatch(k.replace("_","-")) for k in record["actions"]) and
                 type(record["help"]) is list and all(type(k) is str for k in record["help"]),
                 "CATALOG","Invalid or repeated genre template metadata.")
            entries[slug]=(family,record,owner)
    return entries


def catalog():
    return {"schema":VERSION,"templates":[{"id":slug,"family":family,"name":item["name"],
              "help":item["help"],"actions":item["actions"],"native_spatial_scene":family.startswith("3d"),
              "players":2 if family=="multiplayer" else 1}
              for slug,(family,item,_) in sorted(ordered().items())]}


def world(slug):
    """Existing Space3D runtime consumes this editable technical starter geometry."""
    first=sha256(slug.encode()).digest()[0]
    # Collision/light-blocker geometry, not generated visual art.
    props={
        "fps":("range-divider",[-4,0,3],[-3,2.2,6]),
        "tps":("cover-wall",[2.5,0,3],[3,1.4,6]),
        "action-rpg":("ruin-pillar",[-3.5,0,4],[-2.5,3,5]),
        "soulslike":("arena-edge",[3,0,1],[4,1.2,6]),
        "survival":("shelter-ridge",[-4,0,-3],[-2.5,2,-2]),
        "horror":("dark-corridor",[-3,0,3],[-2,2.6,7]),
        "adventure":("relic-plinth",[2,0,2],[3,1,3]),
        "stealth":("sight-blocker",[-3.5,0,3],[-2.5,2.6,7]),
        "exploration":("landmark-ridge",[5,0,5],[7,2,6]),
        "open-world":("sampled-chunk-edge",[-7,0,5],[-4,1,7]),
    }
    prop=props[slug]
    return {"version":1,"ticks":480,"sky":0,
            "palette":["#17253a","#526577","#7c9287","#b1cdc0","#302d44","#775369",
                       "#b2727d","#285975","#479290","#81c8bf"],
            "materials":{"floor":[1,2,3],"obstacle":[4,5,6],"player":[7,8,9]},
            "camera":{"projection":"perspective","distance":6+first%3},
            "player":{"at":[0,0,0],"material":"player"},
            "boxes":[{"id":"floor","min":[-12,-.5,-12],"max":[12,0,12],"material":"floor"},
                     {"id":"obstacle","min":[3.5,0,3.5],"max":[5,1,5],"material":"obstacle"},
                     {"id":prop[0],"min":prop[1],"max":prop[2],"material":"obstacle"}]}


def pin(document):
    return sha256(encode(document)).hexdigest()


def status(state):
    need(type(state) is dict and state.get("status") in END and len(encode(state))<=MAX_FRAME//2,
         "STATE","Invalid or excessive starter state.")
    return state


def _run(w,argv,folder,data=b""):
    exe=w.engine
    need(exe.is_file() and os.access(exe,os.X_OK),"NATIVE","Build the native engine first.")
    with tempfile.TemporaryFile(dir=folder) as out:
        try:
            job=subprocess.run(["/usr/bin/prlimit","--fsize=33554432","--cpu=15","--core=0","--",
                                str(exe),*argv],input=data,stdout=out,stderr=subprocess.PIPE,
                               cwd=folder,env={"PATH":"/usr/bin:/bin","LC_ALL":"C","HOME":str(folder)},
                               timeout=18,check=False)
        except (OSError,subprocess.TimeoutExpired) as exc:
            raise Fault("MR_GENRE_NATIVE","Native sandboxed starter could not run.") from exc
        out.seek(0)
        raw=out.read(32*1024**2+1)
    need(job.returncode==0 and len(raw)<=32*1024**2,"NATIVE","Native starter rejected the input.")
    return raw


def spatial_replay(w,slug,record,commands):
    mappings=record.get("native_moves",{})
    need(type(mappings) is dict and all(type(k) is str and v in NATIVE_MOVES
                                       for k,v in mappings.items()),
         "CATALOG","Invalid native spatial movement mapping.")
    scene=world(slug)
    spatial=[]
    for cmd in commands:
        move=mappings.get(cmd["action"],"idle")
        spatial.append({"action":"n" if move=="jump" else move,
                        "ticks":3,**({"jump":True} if move=="jump" else {})})
    with tempfile.TemporaryDirectory(prefix="mossrail-genre-3d-") as tmp:
        directory=Path(tmp)
        source=directory/"space.json"; source.write_bytes(encode(scene))
        raw=_run(w,["workshop","session3d","--in",str(source)],directory,
                 b"".join(encode(c) for c in spatial+[{"end":True}]))
    rows=[decode(line) for line in raw.splitlines()]
    need(len(rows)==len(commands)+2 and rows[0].get("dimension")==3 and
         all(r.get("ok") is True and type(r.get("state")) is dict for r in rows[1:-1]),
         "NATIVE","Space3D did not acknowledge the complete action sequence.")
    moments=[]
    for i,row in enumerate(rows[1:-1]):
        frame=base64.b64decode(row["indexed_frame"],validate=True)
        need(len(frame)==320*180,"NATIVE","Space3D image dimensions differ from its contract.")
        moments.append({"tick":row["next_tick"],"action":spatial[i]["action"],
                        "position":row["state"]["position"],"grounded":row["state"]["grounded"],
                        "frame_sha256":sha256(frame).hexdigest()})
    return {"engine":"Space3D","scene_sha256":pin(scene),"camera":scene["camera"],
            "steps":moments,"coupling":"native physical replay and genre rules share the action sequence"}


def _wire(sock,doc):
    data=encode(doc)
    need(0<len(data)<=MAX_FRAME,"IPC","Local game frame exceeds budget.")
    sock.sendall(struct.pack("!I",len(data))+data)


def _read(sock):
    def exact(n):
        result=bytearray()
        while len(result)<n:
            cut=sock.recv(n-len(result))
            if not cut:
                raise EOFError
            result.extend(cut)
        return bytes(result)
    n=struct.unpack("!I",exact(4))[0]
    need(1<=n<=MAX_FRAME,"IPC","Invalid local game frame length.")
    return decode(exact(n))


def multiplayer(owner,slug,state,commands,revision=0):
    """Two distinct local peers; server owns actor identity and state revision."""
    clients=[]; peers=[]; threads=[]; accepted=[]; lock=Lock()
    authoritative=[deepcopy(state),revision]
    identity_rejections=[0]
    def worker(peer,actor):
        with peer:
            try:
                while True:
                    req=_read(peer)
                    if req=={"close":True}:
                        return
                    if type(req) is not dict or req.keys()!={"revision","action"} or type(req["action"]) is not dict:
                        _wire(peer,{"ok":False,"error":"invalid-request"});continue
                    with lock:
                        if req["action"].get("actor")!=actor or type(req["action"].get("actor")) is not int:
                            identity_rejections[0]+=1
                            response={"ok":False,"error":"actor-mismatch"}
                        elif type(req["revision"]) is not int or req["revision"]!=authoritative[1]:
                            response={"ok":False,"error":"stale-revision"}
                        else:
                            try:
                                new=status(owner.step(slug,deepcopy(authoritative[0]),req["action"]))
                            except (ValueError,Fault):
                                response={"ok":False,"error":"rules-rejected-action"}
                            else:
                                authoritative[:]=[new,authoritative[1]+1]
                                accepted.append({"actor":actor,"revision":authoritative[1],"sha256":pin(new)})
                                response={"ok":True,"revision":authoritative[1]}
                        _wire(peer,response)
            except (EOFError,OSError,Fault):
                return
    try:
        for actor in (1,2):
            client,peer=socket.socketpair(socket.AF_UNIX,socket.SOCK_STREAM)
            client.settimeout(5);peer.settimeout(5)
            clients.append(client);peers.append(peer)
            t=Thread(target=worker,args=(peer,actor),daemon=True)
            t.start();threads.append(t)
        for cmd in commands:
            actor=cmd.get("actor")
            need(type(actor) is int and actor in (1,2),"ACTION","Multiplayer needs actor 1 or 2.")
            c=clients[actor-1]
            _wire(c,{"revision":revision,"action":cmd})
            reply=_read(c)
            need(reply.get("ok") is True,"ACTION","The authoritative local session rejected the action.")
            revision=reply["revision"]
        for c in clients:
            _wire(c,{"close":True})
    finally:
        for c in clients:
            c.close()
        for t in threads:
            t.join(timeout=2)
    return authoritative[0],revision,{"kind":"AF_UNIX socketpair","peers":2,
                                       "accepted":accepted,"actor_rejections":identity_rejections[0]}


def _source_sha(owner):
    return sha256(Path(owner.__file__).read_bytes()).hexdigest()


def checkpoint(slug,owner,state,revision):
    body={"schema":"mossrail.genre.checkpoint/v1","template":slug,"rules_sha256":_source_sha(owner),
          "revision":revision,"state":state}
    return {**body,"sha256":pin(body)}


def restore(slug,owner,doc):
    need(type(doc) is dict and doc.keys()=={"schema","template","rules_sha256","revision","state","sha256"} and
         doc["schema"]=="mossrail.genre.checkpoint/v1" and doc["template"]==slug and
         doc["rules_sha256"]==_source_sha(owner) and type(doc["revision"]) is int and
         0<=doc["revision"]<=2**31-1,"CHECKPOINT","Invalid or incompatible template checkpoint.")
    fixed={k:v for k,v in doc.items() if k!="sha256"}
    need(doc["sha256"]==pin(fixed),"CHECKPOINT","Template checkpoint bytes were altered.")
    return status(doc["state"]),doc["revision"]


def commands_from(w,script):
    raw=w.read(script,512*1024)[0]
    doc=decode(raw)
    need(type(doc) is dict and doc.keys()=={"actions"},"INPUT","Expected template actions document.")
    return doc["actions"]


def play(w,slug,seed,commands=None,saved=None):
    entry=ordered().get(slug)
    need(entry is not None,"TEMPLATE","Unknown genre starter.")
    family,rec,owner=entry
    need(type(seed) is int and 0<=seed<=2**31-1,"SEED","Use an unsigned bounded seed.")
    if family=="native":
        need(saved is None and commands is None,"INPUT","Native starter uses its own input format.")
        with tempfile.TemporaryDirectory(prefix="mossrail-genre-native-") as tmp:
            folder=Path(tmp); child=folder/"starter"
            _run(w,["--new",str(child),"--template",slug],folder)
            project=decode((child/"project.json").read_bytes())
            check=_run(w,["--validate",str(child),"--input",str(child/"input.json")],folder)
            replay=_run(w,["--project",str(child),"--input",str(child/"input.json"),
                           "--frames","120","--headless","1","--out",str(folder/"replay")],folder)
        return {"schema":VERSION,"template":slug,"family":family,"status":"native-validated",
                "project_sha256":pin(project),"native_validation_sha256":sha256(check).hexdigest(),
                "native_replay_sha256":sha256(replay).hexdigest(),"ticks_requested":120}
    seq=rec["demo"] if commands is None else commands
    if commands is None and slug=="party":
        colors=owner.start(slug,seed)["world"]["sequence"]
        seq=[{"actor":2,"action":colors[0]}]+[{"actor":1,"action":c} for c in colors]
    need(type(seq) is list and len(seq)<=MAX_ACTIONS and
         all(type(c) is dict and type(c.get("action")) is str and c["action"] in rec["actions"] and
             len(encode(c))<=MAX_FRAME//4 for c in seq),
         "ACTION","Expected a bounded list of valid template actions.")
    state,revision=restore(slug,owner,saved) if saved is not None else (status(owner.start(slug,seed)),0)
    extra={}; trace=[]
    if family=="multiplayer":
        state,revision,report=multiplayer(owner,slug,state,seq,revision)
        extra["transport"]=report;trace=report["accepted"]
    else:
        for cmd in seq:
            need(state["status"]=="playing","ACTION","Template has already ended.")
            try:
                state=status(owner.step(slug,deepcopy(state),cmd))
            except (ValueError,TypeError,KeyError) as e:
                raise Fault("MR_GENRE_ACTION",f"Starter action {cmd['action']} was rejected.") from e
            revision+=1
            trace.append({"action":cmd["action"],"revision":revision,"sha256":pin(state)})
        if family.startswith("3d"):
            extra["space3d"]=spatial_replay(w,slug,rec,seq)
    return {"schema":VERSION,"template":slug,"family":family,"status":state["status"],
            "state":state,"trace":trace,"checkpoint":checkpoint(slug,owner,state,revision),**extra}


def scaffold(w, slug, directory, seed):
    """Create a new starter folder with editable manifests and a replay recipe."""
    entry=ordered().get(slug)
    need(entry is not None,"TEMPLATE","Unknown genre starter.")
    family,record,owner=entry
    need(type(seed) is int and 0<=seed<=2**31-1,"SEED","Use an unsigned bounded seed.")
    need(not w.read_only,"WORKSPACE","Scaffolding needs a writable workspace.")
    with w.file(directory) as (parent,name):
        try:
            os.mkdir(name,mode=0o700,dir_fd=parent)
        except FileExistsError as exc:
            raise Fault("MR_GENRE_EXISTS","A project with that name already exists.") from exc
        child=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=parent)
        made=[]
        try:
            doc={"schema":VERSION,"template":slug,"family":family,"seed":seed,"name":record["name"],
                 "actions":record["actions"],"help":record["help"],
                 "entrypoint":"Mossrail genre starter",
                 "players":2 if family=="multiplayer" else 1}
            outputs={"starter.json":doc}
            if family!="native":
                if slug=="party":
                    colors=owner.start(slug,seed)["world"]["sequence"]
                    seq=[{"actor":2,"action":colors[0]}]+[{"actor":1,"action":c} for c in colors]
                else:
                    seq=record["demo"]
                outputs.update({"input.json":{"actions":seq},"start.json":status(owner.start(slug,seed))})
                if family.startswith("3d"):
                    outputs["space.json"]=world(slug)
            for path,content in outputs.items():
                write_new(child,path,encode(content))
                made.append(path)
        except BaseException:
            for path in made:
                os.unlink(path,dir_fd=child)
            os.close(child)
            os.rmdir(name,dir_fd=parent)
            raise
        os.close(child)
    return {"schema":VERSION,"template":slug,"path":directory,"files":made}


def run(w, sub, *, slug=None, seed=73, script=None, saved=None, directory=None):
    if sub=="catalog":
        return catalog()
    if sub=="scaffold":
        return scaffold(w,slug,directory,seed)
    commands=commands_from(w,script) if script else None
    saved=decode(w.read(saved,MAX_FRAME)[0]) if saved else None
    return play(w,slug,seed,commands,saved)
