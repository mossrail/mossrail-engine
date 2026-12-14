"""Deterministic bounded stereo DSP for the offline declarative mixer."""
import math
from mossrail_document import Fault

RULES={
 "lowpass":{"hz":(10,20000)},"highpass":{"hz":(10,20000)},
 "eq":{"hz":(10,20000),"q":(.1,20),"db":(-24,24)},
 "delay":{"ms":(1,2000),"feedback":(0,.9),"wet":(0,1)},
 "echo":{"ms":(1,2000),"feedback":(0,.9),"wet":(0,1)},
 "reverb":{"decay":(0,.9),"wet":(0,1)},
 "chorus":{"ms":(1,50),"depth_ms":(0,20),"hz":(.1,10),"wet":(0,1)},
 "distortion":{"drive":(1,32),"wet":(0,1)},
 "compressor":{"threshold":(.001,1),"ratio":(1,32),"attack_ms":(.1,500),"release_ms":(1,2000)},
 "ducking":{"threshold":(.001,1),"ratio":(1,32),"attack_ms":(.1,500),"release_ms":(1,2000)},
 "limiter":{"ceiling":(.001,1)}}


def need(ok,message):
    if not ok:raise Fault("MR_AUDIO_DSP",message)


def validate(effects,rate,sidechain=False):
    need(type(rate) is int and 8000<=rate<=48000 and type(effects) is list and len(effects)<=8,
         "Expected bounded rate and effect list.")
    for e in effects:
        kind=e.get("type") if type(e) is dict else None
        need(type(kind) is str and kind in RULES,"Unknown effect.")
        rule=RULES[kind]
        need(set(e)=={"type",*rule} and all(type(e[k]) in (int,float) and lo<=e[k]<=hi
             for k,(lo,hi) in rule.items()),"Invalid effect parameters.")
        if kind in ("lowpass","highpass","eq"):need(e["hz"]<rate/2,"Filter must be below Nyquist.")
        if kind=="chorus":need(e["depth_ms"]<e["ms"],"Chorus depth must be less than its delay.")
        if kind=="ducking":need(sidechain,"Ducking requires a sidechain.")


def signal(frames,n):
    need(type(frames) in (tuple,list) and len(frames)==n and all(
         type(f) in (tuple,list) and len(f)==2 and all(type(v) in (int,float) and -1e6<=v<=1e6 for v in f)
         for f in frames),"Expected bounded finite stereo frames.")


def biquad(rows,e,rate):
    kind=e["type"]
    w=math.tau*e["hz"]/rate;c=math.cos(w);alpha=math.sin(w)/(2*e.get("q",math.sqrt(.5)))
    if kind=="eq":
        gain=10**(e["db"]/40)
        b0,b1,b2=1+alpha*gain,-2*c,1-alpha*gain
        a0,a1,a2=1+alpha/gain,-2*c,1-alpha/gain
    else:
        if kind=="lowpass":b0,b1,b2=(1-c)/2,1-c,(1-c)/2
        else:b0,b1,b2=(1+c)/2,-(1+c),(1+c)/2
        a0,a1,a2=1+alpha,-2*c,1-alpha
    b0,b1,b2,a1,a2=(v/a0 for v in (b0,b1,b2,a1,a2))
    l1=l2=r1=r2=0.;out=[]
    for l,r in rows:
        y,z=b0*l+l1,b0*r+r1
        l1,l2=b1*l-a1*y+l2,b2*l-a2*y
        r1,r2=b1*r-a1*z+r2,b2*r-a2*z
        out.append((y,z))
    return out


def comb(rows,taps,feedback,wet):
    rings=[[(0.,0.)]*n for n in taps]; indexes=[0]*len(taps)
    out=[];norm=wet/len(taps)
    for l,r in rows:
        total_l=total_r=0.
        for j,ring in enumerate(rings):
            i=indexes[j];a,b=ring[i];total_l+=a;total_r+=b
            ring[i]=(l+feedback*a,r+feedback*b)
            indexes[j]=(i+1)%taps[j]
        out.append(((1-wet)*l+norm*total_l,(1-wet)*r+norm*total_r))
    return out


def chorus(rows,e,rate):
    width=max(1.,e["ms"]*rate/1000)
    depth=e["depth_ms"]*rate/1000;frequency=math.tau*e["hz"]/rate;wet=e["wet"]
    def tap(x,ch):
        if x<0:return 0.
        idx=int(x)
        if idx>=len(rows)-1:return rows[-1][ch]
        a,b=rows[idx][ch],rows[idx+1][ch]
        return a+(b-a)*(x-idx)
    out=[]
    for i,(l,r) in enumerate(rows):
        shift=depth*math.sin(i*frequency)
        out.append(((1-wet)*l+wet*tap(i-max(1.,width+shift),0),
                    (1-wet)*r+wet*tap(i-max(1.,width-shift),1)))
    return out


def dynamics(rows,e,rate,detector):
    threshold,ratio=e["threshold"],e["ratio"]
    attack=math.exp(-1000/(rate*e["attack_ms"]));release=math.exp(-1000/(rate*e["release_ms"]))
    gain=1.;out=[]
    for (l,r),(x,y) in zip(rows,detector):
        peak=max(abs(x),abs(y))
        target=(peak/threshold)**(1/ratio-1) if peak>threshold else 1.
        blend=attack if target<gain else release
        gain=target+blend*(gain-target)
        out.append((l*gain,r*gain))
    return out


def process(frames,effects,rate,sidechain=None):
    validate(effects,rate,sidechain is not None)
    need(type(frames) in (tuple,list) and len(frames)<=12*rate,"Stereo work budget exceeded.")
    signal(frames,len(frames))
    if sidechain is not None:signal(sidechain,len(frames))
    rows=frames
    for e in effects:
        kind=e["type"]
        if kind in ("lowpass","highpass","eq"):rows=biquad(rows,e,rate)
        elif kind in ("delay","echo"):rows=comb(rows,[max(1,round(e["ms"]*rate/1000))],e["feedback"],e["wet"])
        elif kind=="reverb":rows=comb(rows,[max(1,round(ms*rate/1000)) for ms in (23,37,53)],e["decay"],e["wet"])
        elif kind=="chorus":rows=chorus(rows,e,rate)
        elif kind=="distortion":
            drive,wet=e["drive"],e["wet"]
            rows=[((1-wet)*l+wet*math.tanh(drive*l),(1-wet)*r+wet*math.tanh(drive*r)) for l,r in rows]
        elif kind in ("compressor","ducking"):rows=dynamics(rows,e,rate,rows if sidechain is None else sidechain)
        else:
            ceiling=e["ceiling"];out=[]
            for l,r in rows:
                peak=max(abs(l),abs(r));gain=ceiling/peak if peak>ceiling else 1.
                out.append((l*gain,r*gain))
            rows=out
    return rows if effects else [(float(l),float(r)) for l,r in rows]
