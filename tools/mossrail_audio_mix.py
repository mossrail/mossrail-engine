#!/usr/bin/env python3
"""Offline native-event stereo mixer with verified local PCM media."""
import argparse
from array import array
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import wave

from asset_inventory import InventoryError,project_root
from mossrail_audio_automation import schedule
from mossrail_audio_dsp import process,validate
from mossrail_audio_spatial import spatial
from mossrail_audio_stage import AudioBank
from mossrail_document import Fault,decode,write_new
from scene_bundle_verify import promote

ID=re.compile(r"[A-Za-z][A-Za-z0-9_.-]{0,63}\Z")
HEX=re.compile(r"[0-9a-f]{64}\Z")
RATE=48000


def need(ok,message):
    if not ok:raise Fault("MR_AUDIO_MIX",message)


def shape(x,required,optional=()):
    return type(x) is dict and set(required)<=x.keys()<=set(required)|set(optional)


def scalar(value,lo,hi):
    return type(value) in (int,float) and lo<=value<=hi


def identifier(x):
    return type(x) is str and ID.fullmatch(x) is not None


def read(path,limit):
    with project_root(path.parent) as root:
        fd=os.open(path.name,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW,dir_fd=root)
        with os.fdopen(fd,"rb") as f:
            start=os.fstat(f.fileno())
            need(stat.S_ISREG(start.st_mode) and start.st_nlink==1 and 0<start.st_size<=limit,
                 "Expected a bounded regular input.")
            raw=f.read(limit+1)
            end=os.fstat(f.fileno())
            need(start.st_size==len(raw)==end.st_size and start.st_mtime_ns==end.st_mtime_ns,
                 "Audio input changed on read.")
    return decode(raw)


def setup(score):
    need(shape(score,{"version","rate","duration_ms","listener","obstacles","buses","sources","master"})
         and type(score["version"]) is int and score["version"]==1 and score["rate"]==RATE
         and type(score["rate"]) is int and type(score["duration_ms"]) is int
         and 250<=score["duration_ms"]<=12000,"Expected a bounded score v1 at 48 kHz.")
    buses={}
    need(type(score["buses"]) is list and 1<=len(score["buses"])<=6,"Expected 1–6 audio buses.")
    for row in score["buses"]:
        need(shape(row,{"id","gain","effects"},{"sidechain"}) and identifier(row["id"])
             and row["id"] not in buses and scalar(row["gain"],0,4)
             and ("sidechain" not in row or identifier(row["sidechain"])),"Invalid audio bus.")
        validate(row["effects"],RATE,"sidechain" in row)
        buses[row["id"]]=row
    for key,row in buses.items():
        if "sidechain" in row:
            need(row["sidechain"] in buses and row["sidechain"]!=key,"Unknown or self sidechain bus.")
    validate(score["master"],RATE)
    need(type(score["sources"]) is list and 1<=len(score["sources"])<=16,"Expected 1–16 bounded sources.")
    sources={}
    for row in score["sources"]:
        need(shape(row,{"id","bus","kind","duration_ms"},{
             "frequency","wave","seed","path","sha256","start_ms","gain","pan","pitch","position","velocity",
             "loop","fade_in_ms","fade_out_ms","event","jitter_ms"}) and identifier(row["id"]) and
             row["id"] not in sources and identifier(row["bus"]) and row["bus"] in buses
             and row["kind"] in ("tone","wav"),"Invalid audio source shape.")
        if row["kind"]=="tone":
            need(scalar(row.get("frequency"),20,10000) and row.get("wave","sine") in ("sine","square","triangle","noise")
                 and "path" not in row and "sha256" not in row,"Invalid procedural source.")
        else:
            need(type(row.get("path")) is str and type(row.get("sha256")) is str and HEX.fullmatch(row["sha256"])
                 and "frequency" not in row and "wave" not in row,"WAV needs a relative path and source digest.")
        need(scalar(row.get("gain",1),0,4) and scalar(row.get("pan",0),-1,1) and
             scalar(row.get("pitch",1),.25,4) and type(row.get("loop",False)) is bool,
             "Invalid gain, pan, pitch or loop.")
        # Geometry is checked even if its event is not observed in this replay.
        where=spatial(score["listener"],row,score["obstacles"])
        sources[row["id"]]=(row,where)
    frames=score["duration_ms"]*48
    operations=len(buses)+len(sources)+sum(len(row["effects"]) for row in buses.values())+len(score["master"])
    need(frames*operations<=6_000_000,"Score exceeds the sample/voice/effect work budget.")
    return buses,sources,frames


def peak(rows):
    return max((max(abs(l),abs(r)) for l,r in rows),default=0.)


def waveform(samples):
    pcm=array("h")
    clipped=0
    for l,r in samples:
        for item in (l,r):
            clipped+=abs(item)>1
            sample=round(max(-1.,min(1.,item))*32767)
            pcm.append(sample)
    if sys.byteorder!="little":pcm.byteswap()
    with io.BytesIO() as out:
        with wave.open(out,"wb") as f:
            f.setparams((2,2,RATE,0,"NONE","not compressed"))
            f.writeframes(pcm.tobytes())
        return out.getvalue(),clipped


def sample_source(voice,pos,loop,crossfade):
    if not loop:return voice.sample(pos)
    length=voice.length
    period=length-crossfade
    cursor=pos%period
    this=voice.sample(cursor)
    if crossfade and pos>=period and cursor<crossfade:
        alpha=cursor/crossfade
        return alpha*this+(1-alpha)*voice.sample(period+cursor)
    return this


def merge_animation(telemetry,animation):
    if animation is None:return telemetry
    need(type(animation) is dict and animation.get("ok") is True and
         animation.get("schema")=="mossrail.animation-2d/v1" and type(animation.get("frames")) is list
         and 1<=len(animation["frames"])<=360,"Expected the native animation report.")
    markers=[]
    for i,frame in enumerate(animation["frames"]):
        need(type(frame) is dict and frame.get("frame")==i and type(frame.get("events")) is list
             and len(frame["events"])<=64,"Invalid sampled animation timeline.")
        ids=[]
        for event in frame["events"]:
            direct=event.get("event") if type(event) is dict else None
            need(type(direct) is dict and type(direct.get("id")) is str and
                 identifier("animation."+direct["id"]),"Invalid authored cue identifier.")
            ids.append({"type":"animation."+direct["id"]})
        markers.append(ids)
    if telemetry is None:rows=[]
    else:
        need(type(telemetry) is dict and telemetry.get("version")==1 and telemetry.get("fps")==60 and
             type(telemetry.get("frames")) is list and 1<=len(telemetry["frames"])<=3600
             and telemetry.get("frame_count")==len(telemetry["frames"]),
             "Combined native gameplay and animation reports must both use 60 ticks per second.")
        rows=[]
        for i,row in enumerate(telemetry["frames"]):
            need(type(row) is dict and row.get("frame")==i and type(row.get("events")) is list
                 and len(row["events"])<=256,"Malformed native gameplay timeline.")
            rows.append(list(row["events"]))
    while len(rows)<len(markers):rows.append([])
    for i,events in enumerate(markers):rows[i].extend(events)
    return {"version":1,"fps":60,"frame_count":len(rows),
            "frames":[{"frame":i,"events":events} for i,events in enumerate(rows)]}


def compose(score,telemetry,media_root):
    buses,sources,frames=setup(score)
    cues=schedule([row for row,_ in sources.values()],telemetry,RATE,frames)
    channels={k:([0.]*frames,[0.]*frames) for k in buses}
    delivered=[]
    with AudioBank(media_root,RATE) as bank:
        for cue in cues:
            id_=cue["source"]
            row,loc=sources[id_];dest_l,dest_r=channels[row["bus"]]
            v=bank.open_voice(row)
            start,n=cue["start"],cue["samples"]
            rate_ratio=v.rate/RATE*row.get("pitch",1)*loc["doppler"]
            angle=(loc["pan"]+1)*math.pi/4
            gain=row.get("gain",1)*loc["gain"]
            pan_l,pan_r=math.cos(angle)*gain,math.sin(angle)*gain
            lowpass=loc["lowpass_hz"]
            damp=math.exp(-math.tau*lowpass/RATE) if lowpass<RATE/2 else 0.
            previous=0.
            source_peak=0.
            crossfade=min(v.length//8,max(1,v.rate//200)) if row.get("loop",False) and row["kind"]=="wav" else 0
            for i in range(n):
                dry=sample_source(v,i*rate_ratio,row.get("loop",False),crossfade)
                if damp:
                    previous=damp*previous+(1-damp)*dry
                    dry=previous
                attack=min(1.,i/cue["fade_in"]) if cue["fade_in"] else 1.
                release=min(1.,(n-i-1)/cue["fade_out"]) if cue["fade_out"] else 1.
                dry*=min(attack,release)
                l,r=dry*pan_l,dry*pan_r
                source_peak=max(source_peak,abs(l),abs(r))
                dest_l[start+i]+=l
                dest_r[start+i]+=r
            delivered.append({"id":id_,"bus":row["bus"],**{k:value for k,value in cue.items() if k!="source"},
                              "spatial":loc,"voice":v.stats(),"loop_crossfade_frames":crossfade,"peak":source_peak})
    raw_buses={name:list(zip(*pair)) for name,pair in channels.items()}
    mix_l=[0.]*frames;mix_r=[0.]*frames
    bus_report={}
    for key,row in buses.items():
        raw=raw_buses[key]
        calculated=process(raw,row["effects"],RATE,raw_buses.get(row.get("sidechain")))
        gain=row["gain"]
        for i,(l,r) in enumerate(calculated):
            mix_l[i]+=gain*l;mix_r[i]+=gain*r
        bus_report[key]={"input_peak":peak(raw),"output_peak":gain*peak(calculated),"sidechain":row.get("sidechain")}
    before=list(zip(mix_l,mix_r))
    after=process(before,score["master"],RATE)
    audio,clipped=waveform(after)
    report={"schema":"mossrail.audio-mix/v1","rate":RATE,"frames":frames,"channels":2,
            "wav_sha256":hashlib.sha256(audio).hexdigest(),"sources":delivered,
            "skipped":[key for key in sources if key not in {item["id"] for item in delivered}],
            "buses":bus_report,
            "master":{"input_peak":peak(before),"output_peak":peak(after),"clipped_samples":clipped}}
    return report,audio


def publish(destination,files):
    with project_root(destination.parent) as root:
        name=".mossrail-audio-"+secrets.token_hex(16)
        os.mkdir(name,0o700,dir_fd=root)
        directory=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=root)
        written=[];moved=False
        try:
            for filename,data in files.items():
                write_new(directory,filename,data)
                written.append(filename)
            os.fsync(directory)
            promote(root,name,destination.name)
            moved=True
            os.fsync(root)
        finally:
            if not moved:
                for filename in written:
                    try:os.unlink(filename,dir_fd=directory)
                    except OSError:pass
                try:os.rmdir(name,dir_fd=root)
                except OSError:pass
            os.close(directory)


def main():
    p=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    p.add_argument("--score",type=Path,required=True)
    p.add_argument("--media-root",type=Path,required=True)
    p.add_argument("--telemetry",type=Path)
    p.add_argument("--animation",type=Path,help="Optional native 60 Hz animation-2d cue report")
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        telemetry=read(a.telemetry,16*1024*1024) if a.telemetry else None
        if a.animation:telemetry=merge_animation(telemetry,read(a.animation,8*1024*1024))
        report,audio=compose(read(a.score,512*1024),telemetry,a.media_root)
        payload=json.dumps(report,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()+b"\n"
        publish(a.out,{"audio.wav":audio,"report.json":payload})
        sys.stdout.buffer.write(payload)
    except (Fault,InventoryError,OSError,ValueError,ArithmeticError,TypeError,KeyError,RecursionError,wave.Error) as err:
        print(json.dumps({"ok":False,"diagnostic":err.data.get("code","MR_AUDIO_MIX") if isinstance(err,Fault)
                          else getattr(err,"code","MR_AUDIO_MIX")}),file=sys.stderr)
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
