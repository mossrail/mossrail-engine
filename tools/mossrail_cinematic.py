"""Render a bounded branching cinematic through Mossrail's native offscreen scene renderer."""
import re
import subprocess

from mossrail_document import Fault, decode, encode, sha
from mossrail_feedback import staging
from mossrail_cinematic_timeline import schedule
from mossrail_cinematic_camera import stage
from mossrail_cinematic_sound import mix
from mossrail_cinematic_post import captions,finish_frame

SCHEMA="mossrail.cinematic/v1"
REPORT="mossrail.cinematic-report/v1"
FIELDS=frozenset(("schema","scene","fps","entry","shots"))
SHOT=frozenset(("duration_ms","source_ms","rail","next","choices","transition","post",
                "audio","subtitles","events","lip_node"))
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


def need(ok,message,code="MR_CINEMA_SCHEMA"):
    if not ok:
        raise Fault(code,message)


def whole(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def load(workspace,path,cap):
    raw,_=workspace.read(path,cap)
    try:
        return raw,decode(raw)
    except Fault:
        raise Fault("MR_CINEMA_SCHEMA","Expected strict UTF-8 timeline JSON.") from None


def read(workspace,sequence,choices):
    raw,q=load(workspace,sequence,128*1024)
    need(type(q) is dict and q.keys()==FIELDS and q["schema"]==SCHEMA
         and type(q["scene"]) is str and len(q["scene"])<=512 and type(q["shots"]) is dict,
         "Expected a strict cinematic v1 sequence and scene reference.")
    for shot in q["shots"].values():
        need(type(shot) is dict and shot.keys()==SHOT and whole(shot["duration_ms"],1,10_000)
             and whole(shot["source_ms"],0,120_000) and shot["source_ms"]+shot["duration_ms"]<=120_000
             and (shot["lip_node"] is None or type(shot["lip_node"]) is str),
             "Invalid cinematic shot or source interval.")
        trans=shot["transition"]
        need(type(trans) is dict and trans.keys()=={"in_ms","out_ms"}
             and all(whole(v,0,shot["duration_ms"]) for v in trans.values())
             and trans["in_ms"]+trans["out_ms"]<=shot["duration_ms"],
             "Fade intervals must fit within a shot without overlap.")
        events=shot["events"]
        need(type(events) is list and len(events)<=32,"At most 32 marked events per shot.")
        for e in events:
            need(type(e) is dict and e.keys()=={"at_ms","name"}
                 and whole(e["at_ms"],0,shot["duration_ms"]-1) and type(e["name"]) is str and ID.fullmatch(e["name"]),
                 "Expected bounded event markers inside their shot.")
        need(type(shot["audio"]) is list and len(shot["audio"])<=16
             and type(shot["subtitles"]) is list and len(shot["subtitles"])<=32
             and type(shot["post"]) is dict,"Expected bounded audio, subtitle and post tracks.")
    decisions={} if choices is None else load(workspace,choices,16*1024)[1]
    t=schedule(q["shots"],q["entry"],decisions,q["fps"])
    need(t["duration_ms"]<=10_000,"Selected cinematic exceeds the 10 second budget.")
    return raw,q,t


def fade(trans,t,duration):
    if trans["in_ms"] and t<trans["in_ms"]:
        return 1-t/trans["in_ms"]
    if trans["out_ms"] and t>duration-trans["out_ms"]:
        return 1-(duration-t)/trans["out_ms"]
    return 0.


def native(engine,scene,staged,source_ms,index):
    source=staged/f"scene-{index:03}.json"
    data=encode(scene)
    need(len(data)<=8*1024*1024,"Cinematic source staging exceeds 8 MiB.")
    source.write_bytes(data)
    work=staged/f"native-{index:03}"
    try:
        result=subprocess.run([engine,"scene-visual","render",source,"--out",work,"--time-ms",str(source_ms)],
                              cwd=staged,capture_output=True,timeout=15)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise Fault("MR_CINEMA_RENDER","Native cinematic frame did not complete.") from exc
    need(result.returncode==0,"Native renderer rejected the cinematic frame.","MR_CINEMA_RENDER")
    return work/"frame.png"


def render(workspace,opt):
    seq,plan,timeline=read(workspace,opt["sequence"],opt["choices"])
    scene_raw,scene=load(workspace,plan["scene"],8*1024*1024)
    shots=plan["shots"]
    # Event markers stay inert and are projected only from the selected path.
    projected=[{"shot":row["id"],"time_ms":row["start_ms"]+e["at_ms"],"name":e["name"]}
               for row in timeline["shots"] for e in shots[row["id"]]["events"]]
    projected.sort(key=lambda item:(item["time_ms"],item["shot"],item["name"]))
    info={"schema":REPORT,"sequence_sha256":sha(seq),"scene_sha256":sha(scene_raw),
          "timeline":timeline,"events":projected,"skipped":opt["skip"],
          "frames":[],"audio":None,"subtitles":None}
    if opt["skip"]:
        return info
    need(opt["out"] is not None,"Rendering needs a new output directory.")
    with staging(opt["out"]) as (scratch,result):
        sound=mix(workspace,shots,timeline,result)
        subs=captions(shots,timeline,result)
        lips={row["index"]:row["amplitude_ppm"]//1000 for row in sound["cues"]}
        for row in timeline["frames"]:
            i=row["index"]; clip=shots[row["shot"]]
            at=row["local_ms"]
            placement=stage(scene,clip if clip["lip_node"] is not None else {k:v for k,v in clip.items() if k!="lip_node"},at,cue=lips.get(i,0))
            frame=native(workspace.engine,placement["scene"],scratch,placement["source_ms"],i)
            label=next((cue for cue in subs if cue["from_ms"]<=row["time_ms"]<cue["to_ms"]),None)
            if label is not None:
                label={key:label[key] for key in ("text","speaker") if key in label}
            destination=f"frame-{i:03}.png"
            painted=finish_frame(frame,result/destination,clip["post"],caption=label,
                                  fade=fade(clip["transition"],at,clip["duration_ms"]))
            info["frames"].append({**row,"file":destination,"camera":placement["camera"],
                                    "lip_applied":placement["lip_applied"],**painted})
        info["audio"]=sound
        info["subtitles"]={"file":"subtitles.srt","cues":subs}
        (result/"cinematic.json").write_bytes(encode(info))
        return info
