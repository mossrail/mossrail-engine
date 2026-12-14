"""Bounded deterministic facial control tracks from annotated dialogue timing."""

import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def _id(v):
    if not isinstance(v,str) or not _ID.fullmatch(v):
        raise ValueError("invalid face identifier")
    return v


def _int(v, low, high):
    if type(v) is not int or not low<=v<=high:
        raise ValueError("invalid integer face value")
    return v


def _number(v, low, high):
    if type(v) not in (int,float) or not low<=v<=high:
        raise ValueError("invalid numeric face control")
    return float(v)


def _rows(value, cap):
    if not isinstance(value,list) or len(value)>cap:
        raise ValueError("invalid facial timeline array")
    return value


def _shape(row, required, extra=()):
    if not isinstance(row,dict) or not required<=row.keys() or row.keys()-required-set(extra):
        raise ValueError("invalid facial control row")
    return row


def _smooth(t):
    return t*t*(3-2*t)


def _between(keys, tick):
    """Return left, right, eased t; pre-roll holds first authored pose."""
    last=keys[0]
    for key in keys[1:]:
        if tick<key[0]:
            return last,key,_smooth(max(0.,(tick-last[0])/(key[0]-last[0])))
        last=key
    return last,last,0.


def sample(frames, *, phonemes, visemes, emotions, gaze=None, gestures=None, beats=None,
           coarticulation=2):
    """Sample at integer frame ticks; spans are annotated, never inferred from audio."""
    frames=_int(frames,1,2048)
    coarticulation=_int(coarticulation,0,8)
    if not isinstance(visemes,dict) or not 1<=len(visemes)<=128:
        raise ValueError("invalid phoneme→viseme mapping")
    mapping={_id(k):None if v is None else _id(v) for k,v in visemes.items()}
    phonemes_out=[]
    end_last=0
    for row in _rows(phonemes,512):
        _shape(row,{"start","end","phoneme"})
        start=_int(row["start"],end_last,frames-1)
        end=_int(row["end"],start+1,frames)
        name=_id(row["phoneme"])
        if name not in mapping:
            raise ValueError("unmapped annotated phoneme")
        phonemes_out.append((start,end,name,mapping[name]))
        end_last=end

    emotion_keys=[]
    channels=set()
    for row in _rows(emotions,128):
        _shape(row,{"tick","context","weights"})
        t=_int(row["tick"],emotion_keys[-1][0]+1 if emotion_keys else 0,frames-1)
        ctx=_id(row["context"])
        raw=row["weights"]
        if not isinstance(raw,dict) or len(raw)>32:
            raise ValueError("invalid emotion pose")
        values={_id(k):_number(v,0,1) for k,v in raw.items()}
        channels.update(values)
        if len(channels)>64:
            raise ValueError("too many face channels")
        emotion_keys.append((t,ctx,values))
    if not emotion_keys:
        emotion_keys=[(0,None,{})]

    gaze_keys=[]
    for row in _rows([] if gaze is None else gaze,128):
        _shape(row,{"tick","yaw_deg","pitch_deg"})
        t=_int(row["tick"],gaze_keys[-1][0]+1 if gaze_keys else 0,frames-1)
        gaze_keys.append((t,_number(row["yaw_deg"],-35,35),_number(row["pitch_deg"],-25,25)))
    if not gaze_keys:
        gaze_keys=[(0,0.,0.)]

    gest=[]
    seen=set()
    for row in _rows([] if gestures is None else gestures,64):
        _shape(row,{"id","kind","channel","start","apex","end","peak"},{"repeat"})
        name,channel,kind=_id(row["id"]),_id(row["channel"]),row["kind"]
        if name in seen or kind not in ("blink","micro"):
            raise ValueError("invalid or repeated facial gesture")
        seen.add(name)
        start=_int(row["start"],0,frames-1)
        apex=_int(row["apex"],start+1,frames-1)
        end=_int(row["end"],apex+1,frames)
        period=None if "repeat" not in row else _int(row["repeat"],end-start+1,frames)
        peak=_number(row["peak"],0,1)
        channels.add(channel)
        if len(channels)>64:
            raise ValueError("too many face channels")
        gest.append((name,kind,channel,start,apex,end,period,peak))

    per_tick={}
    for row in _rows([] if beats is None else beats,128):
        _shape(row,{"tick","id"})
        at=_int(row["tick"],0,frames-1)
        name=_id(row["id"])
        names=per_tick.setdefault(at,[])
        if name in names:
            raise ValueError("duplicate facial direction beat")
        names.append(name)

    result=[]
    onset={}
    gesture_peaks=[]
    for tick in range(frames):
        p,q,t=_between(emotion_keys,tick)
        values={k:p[2].get(k,0.)*(1-t)+q[2].get(k,0.)*t for k in sorted(channels)}
        a,b,g=_between(gaze_keys,tick)
        eye={"yaw_deg":round(a[1]*(1-g)+b[1]*g,6),"pitch_deg":round(a[2]*(1-g)+b[2]*g,6)}

        acts={}
        blinks={}
        for name,kind,ch,start,apex,end,period,peak in gest:
            if tick<start:
                continue
            local=start+(tick-start)%period if period is not None else tick
            if not start<=local<=end:
                continue
            if local==apex:
                gesture_peaks.append({"id":name,"tick":tick})
            value=peak*_smooth((local-start)/(apex-start) if local<=apex else (end-local)/(end-apex))
            if value>0:
                acts[name]=round(value,6)
            if kind=="blink":
                blinks[ch]=max(blinks.get(ch,0.),value)
            else:
                values[ch]=min(1.,values.get(ch,0.)+value)
        for channel,value in blinks.items():
            values[channel]=max(value,values.get(channel,0.))

        mouth={}
        dominant=None
        for k,(start,end,phoneme,channel) in enumerate(phonemes_out):
            if start<=tick<end:
                dominant=phoneme
            if channel is None:
                continue
            if coarticulation:
                center=tick+0.5
                rise=max(0.,min(1.,(center-(start-coarticulation))/(2*coarticulation)))
                fall=max(0.,min(1.,((end+coarticulation)-center)/(2*coarticulation)))
                amplitude=_smooth(min(rise,fall))
            else:
                amplitude=float(start<=tick<end)
            if amplitude>0.:
                onset.setdefault(k,tick)
                mouth[channel]=max(mouth.get(channel,0.),amplitude)
        norm=max(1.,sum(mouth.values()))
        result.append({"tick":tick,"weights":{k:round(v,6) for k,v in values.items()},
                       "visemes":{k:round(v/norm,6) for k,v in sorted(mouth.items())},
                       "phoneme":dominant,"gaze":eye,"context":p[1],
                       "context_blend":{"from":p[1],"to":q[1],"weight":round(t,6)},
                       "gestures":acts,"beats":per_tick.get(tick,[])})

    return {"schema":"mossrail.studio-face-timeline/v1","frames":result,
            "timing":{"coarticulation_ticks":coarticulation,
                      "spans":[{"start":a,"end":b,"phoneme":p,"viseme":v,"first_weight_tick":onset.get(i)}
                               for i,(a,b,p,v) in enumerate(phonemes_out)],
                      "gesture_peaks":gesture_peaks,"beats":sum(map(len,per_tick.values()))}}
