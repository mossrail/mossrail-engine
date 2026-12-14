"""Bounded per-channel camera direction over actual native 3D observations."""
from copy import deepcopy
import math
import re

from mossrail_camera_geometry import clip_camera
from mossrail_document import Fault

MAX_TICKS = 3000
MAX_CAMERAS = 32
MAX_CHANNELS = 8
MAX_KEYS = 64
TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}\Z")
SCHEMA = "MR_CAMERA_SCHEMA"
MODES = ("first-person", "third-person", "topdown", "isometric", "cinematic")
PROJECTIONS = ("perspective", "orthographic")
REQUIRED = {"id", "channel", "mode", "projection"}
OPTIONAL = {"priority", "from", "until", "offset", "look_offset", "fov", "span", "dead_zone",
            "damping", "bounds", "blend_ticks", "radius", "zoom", "path", "anchors", "shake"}


def need(ok, message, code=SCHEMA):
    if not ok:
        raise Fault(code, message)


def ident(value):
    return type(value) is str and TOKEN.fullmatch(value) is not None


def integer(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def numeric(value, lo, hi):
    return type(value) in (int, float) and lo <= value <= hi


def val(value, low, high, name):
    need(numeric(value, low, high), f"Invalid bounded camera {name}.")
    return float(value)


def count(value, low, high, name):
    need(integer(value, low, high), f"Invalid bounded integer camera {name}.")
    return value


def point(raw, cap=256):
    need(type(raw) in (list, tuple) and len(raw) == 3 and all(numeric(x, -cap, cap) for x in raw),
         "Expected three finite bounded camera coordinates.")
    return tuple(float(x) for x in raw)


def keys(raw, fields):
    return type(raw) is dict and raw.keys() == fields


def sum3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def diff(a, b):
    return tuple(x - y for x, y in zip(a, b))


def mix(a, b, t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))


def clamp(value, low, high):
    return min(high, max(low, value))


def rotate(value, yaw):
    x,y,z=value
    angle=math.radians(yaw)
    sin,cos=math.sin(angle),math.cos(angle)
    return (x*cos+z*sin,y,z*cos-x*sin)


def interpolated(rows, tick, interpolate):
    if tick <= rows[0][0]:
        return rows[0][1:]
    for a,b in zip(rows,rows[1:]):
        if tick <= b[0]:
            fraction=(tick-a[0])/(b[0]-a[0])
            return tuple(interpolate(left,right,fraction) for left,right in zip(a[1:],b[1:]))
    return rows[-1][1:]


def track(raw, names, convert):
    need(type(raw) is list and 1 <= len(raw) <= MAX_KEYS, "Expected a bounded camera key track.")
    out=[]
    last=-1
    for item in raw:
        need(keys(item, names) and integer(item["frame"], last+1, MAX_TICKS-1),
             "Camera keys require strictly increasing local ticks.")
        last=item["frame"]
        out.append((last, *convert(item)))
    return tuple(out)


def bounds(raw):
    if raw is None:
        return None
    need(keys(raw, {"min","max"}), "Expected min/max camera follow bounds.")
    lo, hi=point(raw["min"]),point(raw["max"])
    need(all(a<=b for a,b in zip(lo,hi)), "Camera follow bounds are reversed.")
    return lo,hi


def shake(raw):
    if raw is None:
        return None
    need(keys(raw, {"amplitude","period","seed"}), "Expected camera shake amplitude, period and seed.")
    return (val(raw["amplitude"],0,8,"shake amplitude"),count(raw["period"],1,120,"shake period"),
            count(raw["seed"],0,0xFFFFFFFF,"shake seed"))


def _noise(seed, tick, axis):
    word=(seed ^ (tick * 0x9E3779B1) ^ ((axis+1)*0x85EBCA77)) & 0xFFFFFFFF
    word=((word^(word>>16))*0x7FEB352D)&0xFFFFFFFF
    word=((word^(word>>15))*0x846CA68B)&0xFFFFFFFF
    return (word^(word>>16)) / 0xFFFFFFFF * 2 - 1


def _shake(spec, tick):
    amplitude,period,seed=spec
    step,offset=divmod(tick,period)
    a=offset/period
    return tuple(amplitude*((1-a)*_noise(seed,step,i)+a*_noise(seed,step+1,i)) for i in range(3))


def _camera(raw):
    need(type(raw) is dict and REQUIRED <= raw.keys() <= REQUIRED|OPTIONAL
         and ident(raw["id"]) and ident(raw["channel"]) and raw["mode"] in MODES
         and raw["projection"] in PROJECTIONS, "Invalid virtual camera fields, mode or projection.")
    mode=raw["mode"]
    lo=count(raw.get("from",0),0,MAX_TICKS-1,"window start")
    hi=count(raw.get("until",MAX_TICKS),lo+1,MAX_TICKS,"window end")
    offsets={"first-person":(0,1.6,0),"third-person":(0,2.8,-6),
             "topdown":(0,10,0),"isometric":(-6,8,-6),"cinematic":(0,0,0)}
    targets={"first-person":(0,1.6,1),"third-person":(0,1,0),
             "topdown":(0,0,0),"isometric":(0,0,0),"cinematic":(0,0,0)}
    anchors=raw.get("anchors",[])
    need(type(anchors) is list and len(anchors)<=16 and (not anchors or mode not in ("first-person","cinematic")),
         "Framing anchors require a bounded list on a follow camera.")
    need(("path" in raw)==(mode=="cinematic"), "Only cinematic cameras require a position/target track.")
    path=track(raw["path"],{"frame","eye","target"},lambda row:(point(row["eye"]),point(row["target"]))) if mode=="cinematic" else None
    if path:
        need(not ({"offset","look_offset","damping","dead_zone","bounds"} & raw.keys()),
             "Cinematic track cameras do not accept subject-follow offsets or damping.")
        need(all(math.dist(eye,target)>=.01 for _,eye,target in path),
             "Cinematic key eye and target must be distinct.")
    zoom=track(raw["zoom"],{"frame","value"},lambda row:(val(row["value"],.25,4,"zoom"),)) if "zoom" in raw else ((0,1.),)
    radius=val(raw.get("radius",.10 if mode=="third-person" else 0),0,8,"collision radius")
    return {
        "id":raw["id"],"channel":raw["channel"],"mode":mode,"projection":raw["projection"],
        "priority":count(raw.get("priority",0),-10000,10000,"priority"),"from":lo,"until":hi,
        "offset":point(raw.get("offset",offsets[mode])),"look_offset":point(raw.get("look_offset",targets[mode])),
        "fov":val(raw.get("fov",55),25,95,"FOV"),"span":val(raw.get("span",8),.25,200,"vertical span"),
        "dead_zone":val(raw.get("dead_zone",0),0,64,"dead zone"),"damping":val(raw.get("damping",1),0,1,"damping"),
        "bounds":bounds(raw.get("bounds")),"blend_ticks":count(raw.get("blend_ticks",0),0,120,"blend ticks"),
        "radius":radius,"zoom":zoom,"path":path,"anchors":tuple(point(x) for x in anchors),"shake":shake(raw.get("shake")),
    }


class Director:
    """Select one view per channel without writing or advancing game state."""

    def __init__(self, profile):
        need(keys(profile,{"version","cameras"}) and type(profile["version"]) is int and profile["version"]==1
             and type(profile["cameras"]) is list and 1<=len(profile["cameras"])<=MAX_CAMERAS,
             "Expected a bounded camera director v1 profile.")
        cameras=[_camera(raw) for raw in profile["cameras"]]
        ids={x["id"] for x in cameras}
        self._channels=sorted({x["channel"] for x in cameras})
        need(len(ids)==len(cameras) and len(self._channels)<=MAX_CHANNELS,
             "Duplicate virtual camera ID or too many channels.")
        self._cameras={channel:sorted((row for row in cameras if row["channel"]==channel),
                                    key=lambda x:(-x["priority"],x["id"])) for channel in self._channels}
        self._last=-1
        self._follow={}
        self._views={}
        self._blend={}
        self._decisions={}

    def inspect(self):
        return deepcopy(self._decisions)

    @staticmethod
    def _desired(camera, frame, position, yaw, previous):
        tick=frame-camera["from"]
        anchors=camera["anchors"]
        follow=None
        if camera["path"] is not None:
            eye,target=interpolated(camera["path"],tick,mix)
        else:
            tracked=(position,*anchors)
            center=tuple((min(subject[i] for subject in tracked)+max(subject[i] for subject in tracked))/2 for i in range(3))
            if camera["bounds"]:
                lo,hi=camera["bounds"]
                center=tuple(clamp(v,a,b) for v,a,b in zip(center,lo,hi))
            if previous is not None:
                delta=diff(center,previous)
                distance=math.hypot(*delta)
                fraction=max(0.,1-camera["dead_zone"]/distance) if distance else 0.
                follow=mix(previous,center,camera["damping"]*fraction)
            else:
                follow=center
            if camera["mode"] in ("first-person","third-person"):
                eye=sum3(follow,rotate(camera["offset"],yaw))
                target=sum3(follow,rotate(camera["look_offset"],yaw))
            else:
                target=sum3(follow,camera["look_offset"])
                eye=sum3(follow,camera["offset"])
        if camera["shake"]:
            eye=sum3(eye,_shake(camera["shake"],tick))
        zoom,=interpolated(camera["zoom"],tick,lambda a,b,t:a+(b-a)*t)
        fov=math.degrees(2*math.atan(math.tan(math.radians(camera["fov"]/2))/zoom))
        span=camera["span"]/zoom
        if anchors:
            # Conservative spherical framing for a fixed 16:9 native view;
            # obstruction can still prevent exact screen-space visibility.
            radius=max(math.dist(x,target) for x in (position,*anchors))
            span=max(span,radius*2.2)
            fov=max(fov, math.degrees(2*math.atan2(radius*1.1,max(.1,math.dist(eye,target)-radius))))
        return {"eye":list(eye),"target":list(target),"projection":camera["projection"],
                "fov":clamp(fov,25,95),"span":clamp(span,.25,200),
                "hide_player":camera["mode"]=="first-person"},follow

    def step(self, frame, position, yaw, obstacles):
        """Observe a native tick and return exact renderer view arguments."""
        need(integer(frame,0,MAX_TICKS-1) and frame==self._last+1,"Camera ticks must be consecutive.")
        position=point(position)
        yaw=val(yaw,-360,360,"yaw")
        need(type(obstacles) in (list,tuple) and len(obstacles)<=256,"Expected a bounded camera obstacle collection.")
        nextViews,nextFollow,nextBlend,decisions={},{},{},{}
        for channel,candidates in self._cameras.items():
            camera=next((row for row in candidates if row["from"]<=frame<row["until"]),None)
            if camera is None:
                continue
            ident_=camera["id"]
            old=self._views.get(channel)
            prior=self._decisions.get(channel,{}).get("camera")
            changed=prior!=ident_
            proposal,follow=self._desired(camera,frame,position,yaw,
                                          None if changed else self._follow.get(channel))
            transition=self._blend.get(channel) if not changed else None
            if changed and old is not None and camera["blend_ticks"]:
                transition=(prior,old,frame,camera["blend_ticks"])
            diagBlend=None
            if transition is not None:
                source,old,start,duration=transition
                t=min(1.,(frame-start+1)/duration)
                toward=t>=.5
                for key in ("eye","target"):
                    proposal[key]=list(mix(old[key],proposal[key],t))
                for key in ("fov","span"):
                    proposal[key]=old[key]+(proposal[key]-old[key])*t
                if not toward:
                    for key in ("projection","hide_player"):
                        proposal[key]=old[key]
                if t<1.:
                    nextBlend[channel]=transition
                diagBlend={"from":source,"to":ident_,"weight":t}
            point(proposal["target"])
            point(proposal["eye"])
            obstruction=None
            if camera["radius"]>0:
                proposal["eye"],obstruction=clip_camera(proposal["target"],proposal["eye"],obstacles,camera["radius"])
            need(math.dist(proposal["target"],proposal["eye"])>=.01,
                 "Camera focus is obstructed or eye and target are too close for a native view.",
                 "MR_CAMERA_OBSTRUCTION" if obstruction is not None else SCHEMA)
            nextViews[channel]=proposal
            nextFollow[channel]=follow
            decisions[channel]={"camera":ident_,"blend":diagBlend,"obstruction":obstruction}
        self._last=frame
        self._views,self._follow,self._blend,self._decisions=nextViews,nextFollow,nextBlend,decisions
        return deepcopy(nextViews)
