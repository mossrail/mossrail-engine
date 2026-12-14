"""Read-only world-space motion QA from sampled skeletal poses."""
import math

_NAMES = {"slip", "penetration", "reach", "velocity_jump", "acceleration", "support_distance"}


def _number(v, low=-1e9, high=1e9):
    if type(v) not in (int,float) or not low<=v<=high:
        raise ValueError("motion value is nonfinite or out of bounds")
    return float(v)


def _xyz(v):
    if not isinstance(v,(tuple,list)) or len(v)!=3:
        raise ValueError("expected motion vec3")
    return tuple(_number(x) for x in v)


def _rows(v,n):
    if not isinstance(v,list) or len(v)>n:
        raise ValueError("motion sample list exceeds bounds")
    return v


def _tick(v):
    if type(v) is not int or not 0<=v<=10**9:
        raise ValueError("bad motion tick")
    return v


def _turn(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def _hull(points):
    p=sorted(set(points))
    if len(p)<3:
        return p
    def half(rows):
        out=[]
        for a in rows:
            while len(out)>=2 and _turn(out[-2],out[-1],a)<=0:
                out.pop()
            out.append(a)
        return out[:-1]
    return half(p)+half(reversed(p))


def _edge_distance(p,a,b):
    x,y=b[0]-a[0],b[1]-a[1]
    u=x*x+y*y
    t=max(0.,min(1.,((p[0]-a[0])*x+(p[1]-a[1])*y)/u)) if u else 0.
    return math.dist(p,(a[0]+t*x,a[1]+t*y))


def _support(p,h):
    if len(h)>=3 and all(_turn(a,b,p)>=0 for a,b in zip(h,h[1:]+h[:1])):
        return 0.
    return min(_edge_distance(p,a,b) for a,b in zip(h,h[1:]+h[:1])) if h else None


def review(frames, *, masses, arcs=None, limits=None):
    """Review world samples (Y up), with measurements in units per native tick.

    Absent lock captures first observed planted position per consecutive run.
    Support uses point contacts only; no foot sole area is inferred. COM is an
    authored discrete bone-mass estimate, not physical balance simulation.
    """
    if not 1<=len(_rows(frames,2048)):
        raise ValueError("empty motion frames")
    if (not isinstance(masses,dict) or not 1<=len(masses)<=128 or
            any(not isinstance(k,str) or not 1<=len(k)<=96 for k in masses)):
        raise ValueError("invalid motion masses")
    weights={k:_number(v,1e-12,1e9) for k,v in sorted(masses.items())}
    total=sum(weights.values())
    limits={} if limits is None else limits
    if not isinstance(limits,dict) or set(limits)-_NAMES:
        raise ValueError("invalid motion thresholds")
    limits={k:_number(v,0,1e24) for k,v in limits.items()}
    maxima={k:None for k in sorted(_NAMES)}
    history={}
    support=[]
    previous=None
    velocity=None
    last_dt=None
    contacts={}
    lock_changes=[]
    checks={k:0 for k in maxima}

    def mark(name,value,**witness):
        checks[name]+=1
        if maxima[name] is None or value>maxima[name]["value"]:
            maxima[name]={"value":value,"tick":tick,**witness}

    for frame in frames:
        if not isinstance(frame,dict) or not {"tick","bones","root","feet","hands"}<=frame.keys():
            raise ValueError("invalid motion frame")
        tick=_tick(frame["tick"])
        if previous is not None and tick<=previous[0]:
            raise ValueError("motion sample ticks must strictly increase")
        bones=frame["bones"]
        if (not isinstance(bones,dict) or not 1<=len(bones)<=256 or
                any(not isinstance(k,str) or not 1<=len(k)<=96 for k in bones)):
            raise ValueError("invalid world bone map")
        bones={k:_xyz(v) for k,v in bones.items()}
        if not weights.keys()<=bones.keys():
            raise ValueError("missing COM mass bone")
        history[tick]=bones
        root=_xyz(frame["root"])
        if previous is not None:
            dt=tick-previous[0]
            current=tuple((a-b)/dt for a,b in zip(root,previous[1]))
            if velocity is not None:
                jump=math.dist(current,velocity)
                mark("velocity_jump",jump)
                mark("acceleration",jump/((dt+last_dt)/2))
            velocity,last_dt=current,dt
        previous=(tick,root)
        planted=[]
        next_contacts={}
        seen=set()
        for foot in _rows(frame["feet"],32):
            if (not isinstance(foot,dict) or not {"bone","planted","ground_y"}<=foot.keys() or
                    foot.keys()-{"bone","planted","ground_y","lock"} or type(foot["planted"]) is not bool):
                raise ValueError("invalid foot sample")
            bone=foot["bone"]
            if not isinstance(bone,str) or bone not in bones or bone in seen:
                raise ValueError("missing or duplicate foot bone")
            seen.add(bone)
            x,y,z = bones[bone]
            ground = _number(foot["ground_y"])
            mark("penetration",max(0.,ground-y),bone=bone)
            lock = _xyz(foot["lock"]) if "lock" in foot else None
            if not foot["planted"]:
                if lock is not None:
                    raise ValueError("airborne foot cannot have a plant lock")
                continue
            anchor=contacts.get(bone,lock or (x,y,z))
            if bone in contacts and lock is not None and lock!=anchor and len(lock_changes)<128:
                lock_changes.append({"tick":tick,"bone":bone})
            next_contacts[bone]=anchor
            mark("slip",math.dist((x,z),(anchor[0],anchor[2])),bone=bone,lock_xz=[anchor[0],anchor[2]])
            planted.append((x,z))
        contacts=next_contacts

        seen.clear()
        for hand in _rows(frame["hands"],32):
            if not isinstance(hand,dict) or hand.keys()!={"bone","target"}:
                raise ValueError("invalid hand sample")
            bone=hand["bone"]
            if not isinstance(bone,str) or bone not in bones or bone in seen:
                raise ValueError("missing or duplicate hand bone")
            seen.add(bone)
            mark("reach",math.dist(bones[bone],_xyz(hand["target"])),bone=bone)
        center=tuple(sum(weights[k]*bones[k][i] for k in weights)/total for i in range(3))
        hull=_hull(planted)
        distance=_support((center[0],center[2]),hull)
        if distance is not None:
            mark("support_distance",distance)
        support.append({"tick":tick,"com_xyz":list(center),"hull_xz":[list(p) for p in hull],
                        "distance":distance,"root_velocity":velocity})

    arc_reports=[]
    seen=set()
    for arc in _rows([] if arcs is None else arcs,64):
        if not isinstance(arc,dict) or not {"id","bone","start","apex","end"}<=arc.keys() or (
                arc.keys()-{"id","bone","start","apex","end","axis"}):
            raise ValueError("invalid motion arc")
        name,bone=arc["id"],arc["bone"]
        if (not isinstance(name,str) or not 1<=len(name)<=96 or name in seen or
                not isinstance(bone,str)):
            raise ValueError("invalid or duplicate motion arc name")
        seen.add(name)
        start,apex,end=(_tick(arc[k]) for k in ("start","apex","end"))
        axis=arc.get("axis","y")
        if axis not in ("x","y","z") or not start<apex<end or any(t not in history for t in (start,apex,end)):
            raise ValueError("arc needs ordered sampled start/apex/end and an axis")
        i="xyz".index(axis)
        path=[(t,bones[bone]) for t,bones in history.items() if start<=t<=end and bone in bones]
        if len(path)!=sum(start<=t<=end for t in history):
            raise ValueError("arc bone missing")
        top=max(path,key=lambda row:(row[1][i],-row[0]))
        a,b=path[0][1],path[-1][1]
        maximum=0.
        for t,p in path:
            q=tuple(u+(v-u)*(t-start)/(end-start) for u,v in zip(a,b))
            maximum=max(maximum,math.dist(p,q))
        arc_reports.append({"id":name,"axis":axis,"authored_apex_tick":apex,"observed_apex_tick":top[0],
                            "apex_error_ticks":abs(apex-top[0]),"max_chord_deviation":maximum,
                            "apex_above_endpoints":top[1][i]-max(a[i],b[i])})
    failed=[{"metric":k,"threshold":n,"observed":maxima[k]} for k,n in sorted(limits.items())
            if maxima[k] is None or maxima[k]["value"]>n]
    return {"schema":"mossrail.studio-motion-review/v1","ok":not failed and not lock_changes,
            "maxima":maxima,"coverage":checks,"failures":failed,
            "plant_lock_changes":lock_changes,"support":support,"arcs":arc_reports}
