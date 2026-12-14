"""Compute bounded pacing and route evidence from native replay projections."""

from collections import Counter
import re

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_KINDS={"start","route","poi","landmark","tutorial","rest","safe","encounter","secret","checkpoint","exit","goal"}


def _id(x):
    if not isinstance(x,str) or not _ID.fullmatch(x):
        raise ValueError("invalid pacing identifier")
    return x


def _int(x,a,b):
    if type(x) is not int or not a<=x<=b:
        raise ValueError("invalid pacing integer")
    return x


def _num(x):
    if type(x) not in (int,float) or not -1e9<=x<=1e9:
        raise ValueError("invalid pacing coordinate")
    return x


def _vec(x,n):
    if not isinstance(x,(tuple,list)) or len(x)!=n:
        raise ValueError("invalid pacing vector")
    return tuple(_num(v) for v in x)


def _rect(x):
    a,b,w,h=_vec(x,4)
    if not w>0 or not h>0:
        raise ValueError("pacing rectangle must be nonempty")
    return a,b,a+w,b+h


def _inside(rect,point):
    a,b,c,d=rect
    x,y=point
    return a<=x<c and b<=y<d


def _blocked(a,b,rect):
    # Segment intersection against authored blocker geometry only.
    low,high=0.,1.
    for p,q,lo,hi in zip(a,b,rect[:2],rect[2:]):
        diff=q-p
        if not diff:
            if not lo<=p<=hi:
                return False
            continue
        e,f=sorted(((lo-p)/diff,(hi-p)/diff))
        low,high=max(low,e),min(high,f)
        if low>high:
            return False
    return high>0 and low<1


def _sequence(names,zones,allow_empty):
    if not isinstance(names,(tuple,list)) or len(names)>len(zones) or (not names and not allow_empty):
        raise ValueError("invalid zone order")
    names=tuple(_id(n) for n in names)
    if len(set(names))!=len(names) or set(names)-zones.keys():
        raise ValueError("zone order must contain distinct authored IDs")
    return names


def review(frames, *, zones, required_order, optional_order=None, tutorial=None, fps=60):
    """Frame order is native ticks. Camera is a world-space half-open AABB.

    Visits are inclusive tick intervals, and duration counts observed ticks.
    For overlapping zones, all dwell is counted; transition/backtrack evidence
    uses first declared zone at each frame. Goal means an event, not proximity.
    """
    fps=_int(fps,1,1000)
    if not isinstance(frames,(tuple,list)) or not 1<=len(frames)<=4096:
        raise ValueError("requires 1..4096 replay frames")
    if not isinstance(zones,list) or not 1<=len(zones)<=64:
        raise ValueError("requires 1..64 pacing zones")
    known={}
    for row in zones:
        if (not isinstance(row,dict) or not {"id","kind","rect"}<=row.keys() or
                row.keys()-{"id","kind","rect","intensity","min_ticks"}):
            raise ValueError("invalid pacing zone")
        name,kind=_id(row["id"]),_id(row["kind"])
        if name in known or kind not in _KINDS:
            raise ValueError("duplicate or unknown pacing zone")
        known[name]=(kind,_rect(row["rect"]),_int(row.get("intensity",0),0,1000),
                     _int(row.get("min_ticks",0),0,4096))
    required=_sequence(required_order,known,False)
    optional=_sequence([] if optional_order is None else optional_order,known,True)
    vis=[]
    camera_count=0
    if tutorial is not None:
        if (not isinstance(tutorial,dict) or not {"zone","landmark"}<=tutorial.keys() or
                tutorial.keys()-{"zone","landmark","min_visible_ticks","blockers"}):
            raise ValueError("invalid tutorial witness")
        zone=_id(tutorial["zone"])
        if zone not in known or known[zone][0]!="tutorial":
            raise ValueError("tutorial requires an authored tutorial zone")
        landmark=_vec(tutorial["landmark"],2)
        min_visible=_int(tutorial.get("min_visible_ticks",1),1,4096)
        occluders=tutorial.get("blockers",[])
        if not isinstance(occluders,list) or len(occluders)>64:
            raise ValueError("tutorial blocker budget exceeded")
        occluders=[_rect(r) for r in occluders]

    visits={name:[] for name in known}
    trail=[]
    reached=[]
    overlaps=0
    prior=None
    last_primary=None
    first_encounter=None
    last_encounter=None
    previous_encounter=False
    recovery=[]
    pending=[]
    for i,frame in enumerate(frames):
        if (not isinstance(frame,dict) or not {"tick","pos"}<=frame.keys() or
                frame.keys()-{"tick","pos","events","camera"}):
            raise ValueError("invalid pacing frame")
        tick=_int(frame["tick"],0,10**9)
        if prior is not None and tick!=prior+1:
            raise ValueError("durations require consecutive native frames")
        prior=tick
        point=_vec(frame["pos"],2)
        events=frame.get("events",[])
        if not isinstance(events,list) or len(events)>64:
            raise ValueError("invalid replay event list")
        ev=[_id(e) for e in events]
        for occurrence in ev:
            if occurrence=="goal":
                reached.append(tick)
        entered=[name for name,(_,rect,_,_) in known.items() if _inside(rect,point)]
        if len(entered)>1:
            overlaps+=1
        for name in entered:
            runs=visits[name]
            if runs and runs[-1][1]==tick-1:
                runs[-1][1]=tick
            else:
                runs.append([tick,tick])
        primary=entered[0] if entered else None
        if primary is not None and primary!=last_primary:
            trail.append({"zone":primary,"tick":tick})
        last_primary=primary
        active_enc=next((n for n in entered if known[n][0]=="encounter"),None)
        if active_enc is not None:
            if not previous_encounter:
                first_encounter=tick
            last_encounter=tick
        elif previous_encounter:
            pending.append((first_encounter,last_encounter))
        previous_encounter=active_enc is not None
        rest=next((n for n in entered if known[n][0] in ("rest","safe")),None)
        if rest is not None and pending:
            for start,end in pending:
                recovery.append({"encounter_start":start,"encounter_last_tick":end,
                                 "rest_zone":rest,"rest_start":tick,"rest_after_ticks":tick-end})
            pending=[]
        camera=None
        if "camera" in frame and frame["camera"] is not None:
            camera=_vec(frame["camera"],4)
            if not (camera[0]<camera[2] and camera[1]<camera[3]):
                raise ValueError("invalid actual camera extent")
        if tutorial is not None and camera is not None and not visits[zone]:
            camera_count+=1
            if _inside(camera,landmark) and not any(_blocked(point,landmark,r) for r in occluders):
                vis.append(tick)

    summary={}
    for name,(kind,rect,intensity,minimum) in known.items():
        rows=visits[name]
        ticks=sum(b-a+1 for a,b in rows)
        max_run=max((b-a+1 for a,b in rows),default=0)
        summary[name]={"kind":kind,"rect_xyxy":list(rect),"intensity":intensity,
                       "visits":rows,"total_ticks":ticks,"seconds":ticks/fps,
                       "max_contiguous_ticks":max_run,"min_contiguous_ticks":minimum,
                       "observed_first_tick":None if not rows else rows[0][0],
                       "min_dwell_met":max_run>=minimum}
    def order_result(names):
        first=[summary[q]["observed_first_tick"] for q in names]
        complete=all(t is not None for t in first)
        return {"expected":list(names),"first_ticks":first,"present":complete,
                "ordered":complete and all(a<b for a,b in zip(first,first[1:])),
                "dwell_met":all(summary[q]["min_dwell_met"] for q in names)}
    main=order_result(required)
    side=order_result(optional) if optional else None
    transitions=Counter()
    reverse=[]
    backtracks=[]
    for a,b in zip(trail,trail[1:]):
        x,y=a["zone"],b["zone"]
        if x==y:
            continue
        if transitions[(y,x)]:
            reverse.append({"from":x,"to":y,"tick":b["tick"]})
        transitions[(x,y)]+=1
    for a,b,c in zip(trail,trail[1:],trail[2:]):
        if a["zone"]==c["zone"]!=b["zone"]:
            backtracks.append({"at":a["zone"],"via":b["zone"],"return_tick":c["tick"]})
    lesson=None
    if tutorial is not None:
        lesson={"zone":zone,"first_zone_tick":summary[zone]["observed_first_tick"],
                "available_camera_ticks_before_zone":camera_count,"visible_ticks_before_zone":len(vis),
                "first_visible_tick":min(vis,default=None),"last_visible_tick":max(vis,default=None),
                "min_visible_ticks":min_visible,"ok":bool(vis) and len(vis)>=min_visible and bool(visits[zone]),
                "scope":"actual camera extent plus optional authored blockers; not pixel or attention evidence"}
    if previous_encounter:
        pending.append((first_encounter,last_encounter))
    rests=[n for n,d in summary.items() if d["kind"] in ("safe","rest")]
    return {"schema":"mossrail.studio-pacing-review/v1",
            "ok":bool(reached) and main["ordered"] and main["dwell_met"] and (lesson is None or lesson["ok"]),
            "fps":fps,"observed_ticks":len(frames),"goal_ticks":reached,
            "zones":summary,"required_order":main,"optional_order":side,
            "secret_zones_seen":[n for n,d in summary.items() if d["kind"]=="secret" and d["visits"]],
            "trail":trail,"overlapping_frames":overlaps,
            "revisited_zones":{n:len(r)-1 for n,r in visits.items() if len(r)>1},
            "reverse_edge_count":len(reverse),"reverse_edge_witnesses":reverse[:64],
            "backtrack_count":len(backtracks),"backtrack_witnesses":backtracks[:64],
            "recovery":recovery,"encounters_without_later_rest":len(pending),"rest_zones":rests,
            "tutorial":lesson,"scope":"deterministic supplied replay, not human pacing inference"}
