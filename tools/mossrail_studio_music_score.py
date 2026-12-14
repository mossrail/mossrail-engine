"""Compile an authored motif score to deterministic sample/tick planning data."""

import json
import re

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_SCHEMA="mossrail.studio-score/v1"


def _id(v):
    if not isinstance(v,str) or not _ID.fullmatch(v):
        raise ValueError("invalid score identifier")
    return v


def _int(v,lo,hi):
    if type(v) is not int or not lo<=v<=hi:
        raise ValueError("invalid score integer")
    return v


def _num(v,lo,hi):
    if type(v) not in (int,float) or not lo<=v<=hi:
        raise ValueError("invalid score number")
    return v


def _rows(v,lo,hi):
    if not isinstance(v,(tuple,list)) or not lo<=len(v)<=hi:
        raise ValueError("invalid score array")
    return v


def _shape(v,required,optional=()):
    if not isinstance(v,dict) or not required<=v.keys() or v.keys()-required-set(optional):
        raise ValueError("invalid score object")
    return v


def _mapping(v,limit):
    if not isinstance(v,dict) or not 1<=len(v)<=limit:
        raise ValueError("invalid score mapping")
    return v


def compile_text(text, *, cues=None):
    """Optional bounded JSON decoder; duplicate keys cannot silently override."""
    if not isinstance(text,(str,bytes)) or len(text)>262144:
        raise ValueError("score JSON size outside limit")
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:
                raise ValueError("duplicate score JSON key")
            out[k]=v
        return out
    return compile_score(json.loads(text,object_pairs_hook=pairs),cues=cues)


def compile_score(doc, *, cues=None):
    """Compile authored notes; no waveform/audio playback is generated."""
    _shape(doc,{"schema","bpm","bar_ticks","rate","instruments","motifs","bars","intensity"},
           ("loop","accents","phrases"))
    if doc["schema"]!=_SCHEMA:
        raise ValueError("unsupported score schema")
    bpm=_int(doc["bpm"],20,320)
    bar_ticks=_int(doc["bar_ticks"],16,3840)
    rate=_int(doc["rate"],8000,48000)
    if bar_ticks%4:
        raise ValueError("4/4 score requires bar ticks divisible by four")
    quarter=bar_ticks//4
    def to_sample(tick):
        return (2*tick*60*rate+bpm*quarter)//(2*bpm*quarter)
    instruments={}
    for name,v in sorted(_mapping(doc["instruments"],16).items()):
        _shape(v,{"wave","attack_ms","release_ms","gain"})
        if v["wave"] not in ("sine","square","triangle","noise"):
            raise ValueError("invalid chip wave")
        instruments[_id(name)]={"wave":v["wave"],"attack_ms":_int(v["attack_ms"],0,1000),
                                "release_ms":_int(v["release_ms"],0,1000),
                                "gain":_num(v["gain"],0,1)}
    motifs={}
    for name,notes in sorted(_mapping(doc["motifs"],64).items()):
        output=[]
        for v in _rows(notes,1,128):
            tick,pitch,length,velocity=_rows(v,4,4)
            tick=_int(tick,0,bar_ticks-1)
            output.append((tick,_int(pitch,0,127),_int(length,1,bar_ticks-tick),_int(velocity,1,127)))
        motifs[_id(name)]=sorted(output)
    bars=_rows(doc["bars"],1,32)
    if doc.get("accents") is not None:
        accents=[_int(x,0,bar_ticks-1) for x in _rows(doc["accents"],1,32)]
        if accents!=sorted(set(accents)):
            raise ValueError("accent positions must be strict and ordered")
    else:
        accents=list(range(0,bar_ticks,quarter))
    def envelope(rows):
        out={}
        for row in _rows(rows,1,len(bars)):
            _shape(row,{"bar","value"})
            b=_int(row["bar"],0,len(bars)-1)
            if b in out or out and b<=max(out):
                raise ValueError("intensity cues must be strict and ordered")
            out[b]=_int(row["value"],0,2)
        if 0 not in out:
            raise ValueError("intensity needs initial value at bar 0")
        return out
    authored=envelope(doc["intensity"])
    effective=authored if cues is None else envelope(cues)
    loop=_rows(doc.get("loop",[0,len(bars)]),2,2)
    l0=_int(loop[0],0,len(bars)-1)
    l1=_int(loop[1],l0+1,len(bars))
    phrases=[]
    seen=set()
    previous=0
    for row in _rows(doc.get("phrases",[]),0,len(bars)):
        _shape(row,{"id","start_bar","end_bar"})
        name=_id(row["id"])
        a=_int(row["start_bar"],previous,len(bars)-1)
        b=_int(row["end_bar"],a+1,len(bars))
        if name in seen:
            raise ValueError("duplicate phrase")
        previous=b
        seen.add(name)
        phrases.append({"id":name,"start_bar":a,"end_bar":b,"start_tick":a*bar_ticks,
                        "end_tick":b*bar_ticks,"start_sample":to_sample(a*bar_ticks),
                        "end_sample":to_sample(b*bar_ticks)})
    notes=[]
    observations=[]
    intensity=effective[0]
    authored_notes=0
    for b,bar in enumerate(bars):
        _shape(bar,{"chord","layers"})
        chord=[_int(p,0,127) for p in _rows(bar["chord"],2,6)]
        harmony={p%12 for p in chord}
        if len(harmony)!=len(chord):
            raise ValueError("bar chord pitch classes must be distinct")
        if b in effective:
            intensity=effective[b]
        entry={"bar":b,"tick":b*bar_ticks,"sample":to_sample(b*bar_ticks),
               "chord":chord,"intensity":intensity,"cue":b in effective,"layers":[]}
        used=set()
        for layer in _rows(bar["layers"],1,12):
            _shape(layer,{"name","motif","instrument","transpose","active_from"},("variant",))
            name,mid,ins=(_id(layer[k]) for k in ("name","motif","instrument"))
            variant=layer.get("variant","forward")
            if name in used or mid not in motifs or ins not in instruments or variant not in ("forward","retrograde"):
                raise ValueError("invalid bar layer or motif variant")
            used.add(name)
            transpose=_int(layer["transpose"],-48,48)
            threshold=_int(layer["active_from"],0,2)
            active=intensity>=threshold
            instrument=instruments[ins]
            last_end={}
            accent_checks=0
            converted=[]
            authored_notes+=len(motifs[mid])
            if authored_notes>16384:
                raise ValueError("expanded score note budget exceeded")
            for t,p,d,v in motifs[mid]:
                local=bar_ticks-t-d if variant=="retrograde" else t
                pitch=_int(p+transpose,0,127)
                if (instrument["attack_ms"]+instrument["release_ms"])*bpm*quarter>d*60000:
                    raise ValueError("instrument envelope exceeds note exposure")
                contained=[x for x in accents if local<=x<local+d]
                if contained and pitch%12 not in harmony:
                    raise ValueError(f"non-chord tone on accent at bar {b}, layer {name}")
                accent_checks+=len(contained)
                converted.append((local,pitch,d,v))
            for t,p,d,v in sorted(converted):
                if t<last_end.get(p,0):
                    raise ValueError("same-pitch layer notes overlap")
                last_end[p]=t+d
                if active:
                    start=b*bar_ticks+t
                    end=start+d
                    notes.append({"bar":b,"tick":start,"end_tick":end,"pitch":p,"velocity":v,
                                  "layer":name,"instrument":ins,"sample":to_sample(start),
                                  "end_sample":to_sample(end)})
            entry["layers"].append({"name":name,"instrument":ins,"motif":mid,"variant":variant,
                                    "transpose":transpose,"active":active,"active_from":threshold,
                                    "accent_checks":accent_checks,"authored_notes":len(converted)})
        observations.append(entry)
    notes.sort(key=lambda n:(n["tick"],n["layer"],n["pitch"],n["end_tick"]))
    total=len(bars)*bar_ticks
    a,b=l0*bar_ticks,l1*bar_ticks
    return {"schema":"mossrail.studio-music-compiled/v1","tempo_bpm":bpm,"bpm":bpm,
            "bar_ticks":bar_ticks,"ticks_per_quarter":quarter,"rate":rate,
            "total_ticks":total,"total_samples":to_sample(total),"meters":"4/4",
            "accents":accents,"instruments":instruments,"bars":observations,"notes":notes,
            "phrases":phrases,"loop":{"start_bar":l0,"end_bar":l1,"start_tick":a,"end_tick":b,
                "start_sample":to_sample(a),"end_sample":to_sample(b)},
            "cue_timing":"explicit bar boundaries, integer sample targets; loop seam must be checked after rendering"}
