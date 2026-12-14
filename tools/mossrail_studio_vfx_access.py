"""Audit rendered effect frames; these are screening heuristics, not certification."""

from collections import Counter
import re

from PIL import Image

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def _int(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError("invalid VFX audit integer")
    return x


def _id(x):
    if not isinstance(x,str) or not _ID.fullmatch(x):
        raise ValueError("invalid VFX audit identifier")
    return x


def _luma(im,size):
    if not isinstance(im,Image.Image) or im.mode not in ("RGB","RGBA") or im.size!=size:
        raise ValueError("all VFX plates require equal RGB/RGBA size")
    raw=im.tobytes()
    step=3 if im.mode=="RGB" else 4
    if step==4 and set(raw[3::4])!={255}:
        raise ValueError("VFX plates must be composited and opaque")
    return bytes((2126*r+7152*g+722*b+5000)//10000
                 for r,g,b in zip(raw[0::step],raw[1::step],raw[2::step]))


def _quant(h,p):
    total=sum(h.values())
    if not total:
        return None
    target=(total*p+99)//100
    for k,n in sorted(h.items()):
        target-=n
        if target<=0:
            return k


def _ratio(value,n):
    return value*1_000_000//n


def _transition(a,b,w,h,threshold):
    x0,y0,x1,y1=w,h,-1,-1
    positive=negative=maximum=0
    # Fixed 16×16 pixel buckets expose localized flashes even below global gate.
    locality=Counter()
    for i,(x,y) in enumerate(zip(a,b)):
        d=y-x
        maximum=max(maximum,d)
        if d>=threshold:
            positive+=1
            py,px=divmod(i,w)
            x0,y0,x1,y1=min(x0,px),min(y0,py),max(x1,px),max(y1,py)
            locality[(px//16,py//16)]+=1
        elif d<=-threshold:
            negative+=1
    peak=None
    if locality:
        def local_ppm(key):
            x,y=key
            return _ratio(locality[key],min(16,w-16*x)*min(16,h-16*y))
        k=min(locality,key=lambda t:(-local_ppm(t),-locality[t],t[1],t[0]))
        peak={"cell_xy":list(k),"positive_pixels":locality[k],"positive_ppm":local_ppm(k)}
    return {"positive_pixels":positive,"negative_pixels":negative,
            "positive_ppm":_ratio(positive,w*h),"negative_ppm":_ratio(negative,w*h),
            "max_positive_delta":maximum,
            "positive_bbox_xyxy":None if not positive else [x0,y0,x1+1,y1+1],
            "peak_local_positive":peak}


def _window(rows,length,trigger):
    first=0
    maximum=0
    members=[]
    for i,row in enumerate(rows):
        if not trigger(row):
            continue
        members.append(row["to_frame"])
        while members[first]<=members[-1]-length:
            first+=1
        maximum=max(maximum,len(members)-first)
    return maximum


def _series(lumas,w,h,delta,area,window):
    rows=[{"from_frame":i-1,"to_frame":i,**_transition(a,b,w,h,delta)}
          for i,(a,b) in enumerate(zip(lumas,lumas[1:]),1)]
    return {"transitions":rows,"peak_positive_area_ppm":max((r["positive_ppm"] for r in rows),default=0),
            "peak_local_positive_ppm":max((r["peak_local_positive"] or {}).get("positive_ppm",0)
                                          for r in rows) if rows else 0,
            "max_positive_transitions_in_window":_window(rows,window,lambda r:r["positive_ppm"]>=area),
            "max_bidirectional_transitions_in_window":_window(rows,window,lambda r:max(
                r["positive_ppm"],r["negative_ppm"])>=area)}


def review(frames, *, fps, baseline=None, telegraphs=None, flash_delta=32,
           min_flash_area_ppm=100000, window_seconds=1):
    """Review treatment frames; optional baseline is the same unmitigated replay.

    Telegraph background must be an independently captured matched no-effect
    plate. Distance values and tier labels are authored context, not inferred.
    """
    fps=_int(fps,1,240)
    delta=_int(flash_delta,1,255)
    area=_int(min_flash_area_ppm,1,1_000_000)
    window=fps*_int(window_seconds,1,10)
    if not isinstance(frames,(list,tuple)) or not 2<=len(frames)<=240 or not isinstance(frames[0],Image.Image):
        raise ValueError("VFX review requires 2..240 rendered frames")
    w,h=frames[0].size
    if not 1<=w*h<=1_048_576:
        raise ValueError("VFX plate size outside limits")
    if baseline is not None and (not isinstance(baseline,(list,tuple)) or len(baseline)!=len(frames)):
        raise ValueError("baseline requires equal-length captured replay")
    telegraphs=[] if telegraphs is None else telegraphs
    if not isinstance(telegraphs,list) or len(telegraphs)>64:
        raise ValueError("too many telegraph observations")
    if w*h*(len(frames)*(2 if baseline is not None else 1)+len(telegraphs))>24_000_000:
        raise ValueError("VFX audit pixel budget exceeded")
    lumas=[_luma(img,(w,h)) for img in frames]
    main=_series(lumas,w,h,delta,area,window)
    pair=None
    if baseline is not None:
        other=[_luma(img,(w,h)) for img in baseline]
        base=_series(other,w,h,delta,area,window)
        reductions=[]
        for tick,(a,b) in enumerate(zip(other,lumas)):
            signed=sum(a)-sum(b)
            reductions.append({"frame":tick,"mean_luma_reduction":signed/(w*h),
                               "darker_pixels":sum(x>y for x,y in zip(a,b)),
                               "brighter_pixels":sum(y>x for x,y in zip(a,b))})
        pair={"baseline":base,"frame_reductions":reductions,
              "peak_positive_area_reduction_ppm":base["peak_positive_area_ppm"]-main["peak_positive_area_ppm"],
              "peak_local_positive_reduction_ppm":base["peak_local_positive_ppm"]-main["peak_local_positive_ppm"],
              "positive_transitions_reduction":base["max_positive_transitions_in_window"]-main["max_positive_transitions_in_window"],
              "replay_identity_verified":False}

    readings=[]
    tiers={}
    seen=set()
    for row in telegraphs:
        if not isinstance(row,dict) or row.keys()!={"id","frame","mask","background","distance","tier"}:
            raise ValueError("invalid telegraph observation")
        key,tier=_id(row["id"]),_id(row["tier"])
        tick=_int(row["frame"],0,len(lumas)-1)
        if (key,tick) in seen:
            raise ValueError("duplicate telegraph sample")
        seen.add((key,tick))
        distance=row["distance"]
        if type(distance) not in (float,int) or not 0<=distance<=1e9:
            raise ValueError("invalid telegraph distance")
        mask=row["mask"]
        if not isinstance(mask,Image.Image) or mask.mode not in ("1","L") or mask.size!=(w,h):
            raise ValueError("telegraph needs equal-size mask")
        data=mask.convert("L").tobytes()
        if set(data)-{0,255} or 255 not in data:
            raise ValueError("telegraph mask must be binary with a positive area")
        bg=_luma(row["background"],(w,h))
        hist=Counter(y-x for on,x,y in zip(data,bg,lumas[tick]) if on)
        abs_hist=Counter()
        for d,n in hist.items():
            abs_hist[abs(d)]+=n
        count=sum(hist.values())
        result={"id":key,"frame":tick,"distance":distance,"tier":tier,"masked_pixels":count,
                "bbox_xyxy":mask.getbbox(),"p10_abs_delta":_quant(abs_hist,10),
                "p50_abs_delta":_quant(abs_hist,50),"p95_abs_delta":_quant(abs_hist,95),
                "median_signed_delta":_quant(hist,50),"mean_abs_delta":sum(x*n for x,n in abs_hist.items())/count,
                "area_at_delta_ppm":_ratio(sum(n for x,n in abs_hist.items() if x>=delta),count)}
        tiers.setdefault(tier,[]).append(result)
        readings.append(result)
    return {"schema":"mossrail.studio-vfx-access/v1","size":[w,h],"fps":fps,
            "thresholds":{"encoded_luma_delta":delta,"area_ppm":area,"window_frames":window},
            "flash":main,"low_brightness_comparison":pair,"telegraphs":readings,
            "distance_tiers":{k:{"samples":len(v),"distance_min":min(r["distance"] for r in v),
                                  "distance_max":max(r["distance"] for r in v),
                                  "median_abs_delta_min":min(r["p50_abs_delta"] for r in v),
                                  "median_abs_delta_max":max(r["p50_abs_delta"] for r in v)}
                              for k,v in sorted(tiers.items())},
            "scope":"encoded luma heuristics; no red-flash, display, perceptual or medical certification"}
