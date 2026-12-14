"""Read-only OpenXR enumeration and canonical XR pose/input adaptation."""
import ctypes as C
import math
import re

XR_EXTENSION=re.compile(r"XR_[A-Z0-9]+_[A-Za-z0-9_]+\Z")


class _Property(C.Structure):
    _fields_=[("type",C.c_int32),("next",C.c_void_p),("extensionName",C.c_char*128),
              ("extensionVersion",C.c_uint32)]


def _extension(value):
    return type(value) is str and len(value)<128 and XR_EXTENSION.fullmatch(value) is not None


def probe():
    out={"loader":False,"enumeration":"loader-unavailable","xr_result":None,"extensions":[],
         "session_created":False,"hardware_tested":False}
    try:
        loader=C.CDLL("libopenxr_loader.so.1",mode=C.RTLD_LOCAL)
    except OSError:
        return out
    out.update(loader=True,enumeration="public-entrypoint-unavailable")
    try:
        query=loader.xrEnumerateInstanceExtensionProperties
    except AttributeError:
        return out
    query.argtypes=[C.c_char_p,C.c_uint32,C.POINTER(C.c_uint32),C.POINTER(_Property)]
    query.restype=C.c_int32
    for attempt in range(2):
        count=C.c_uint32()
        code=query(None,0,C.byref(count),None)
        out.update(xr_result=code,enumeration="runtime-enumeration-failed")
        if code!=0:return out
        if count.value>256:
            out["enumeration"]="extension-budget-exceeded";return out
        limit=count.value
        if not limit:
            out["enumeration"]="enumerated";return out
        items=(_Property*limit)()
        for item in items:item.type=2
        code=query(None,limit,C.byref(count),items);out["xr_result"]=code
        if code==-11 and not attempt:continue
        if code!=0 or count.value>limit:return out
        try:
            versions={}
            for item in items[:count.value]:
                name=bytes(item.extensionName).decode("ascii")
                if not _extension(name) or not item.extensionVersion or name in versions:
                    raise ValueError
                versions[name]=item.extensionVersion
        except (UnicodeError,ValueError):
            out["enumeration"]="invalid-runtime-extension-metadata";return out
        out.update(enumeration="enumerated",extensions=[{"name":n,"version":v} for n,v in sorted(versions.items())])
        return out
    return out


def fields(value, expected):
    if type(value) is not dict or value.keys()!=set(expected.split()):
        raise ValueError("Invalid XR snapshot fields.")


def number(v,low,high):
    if type(v) not in (int,float) or not low<=v<=high:
        raise ValueError("Invalid bounded XR coordinate.")
    return float(v)


def vector(v,size,limit):
    if type(v) is not list or len(v)!=size:raise ValueError("Invalid XR vector.")
    return [number(n,-limit,limit) for n in v]


def pose(value):
    fields(value,"position orientation position_valid orientation_valid")
    has_p,has_q=value["position_valid"],value["orientation_valid"]
    if type(has_p) is not bool or type(has_q) is not bool:raise ValueError("Malformed tracking flags.")
    p=vector(value["position"],3,10000) if has_p else None
    q=vector(value["orientation"],4,1.01) if has_q else None
    if has_q:
        norm=math.hypot(*q)
        if not .99<=norm<=1.01:raise ValueError("Quaternion is not normalized.")
        q=[x/norm for x in q]
    return {"position":p,"orientation":q,"position_valid":has_p,"orientation_valid":has_q}


def map_state(value):
    fields(value,"mode time_ns extensions views controllers")
    mode,stamp,ext=value["mode"],value["time_ns"],value["extensions"]
    views,controllers=value["views"],value["controllers"]
    if (mode not in ("vr","ar") or type(stamp) is not int or not 0<=stamp<2**63 or
       type(ext) is not list or len(ext)>128 or not all(map(_extension,ext)) or len(set(ext))!=len(ext) or
       type(views) is not list or not 1<=len(views)<=2 or type(controllers) is not list or len(controllers)>2):
        raise ValueError("Invalid XR snapshot.")
    hands={}
    for control in controllers:
        fields(control,"hand pose select squeeze");hand=control["hand"]
        if hand not in ("left","right") or hand in hands or type(control["select"]) is not bool:
            raise ValueError("Invalid XR controller.")
        hands[hand]={"hand":hand,"pose":pose(control["pose"]),"select":control["select"],
                     "squeeze":number(control["squeeze"],0,1)}
    return {"schema":"mossrail.xr-state/v1","mode":mode,"time_ns":stamp,
            "space":"right-handed-meters-negative-z-forward","extensions":sorted(ext),
            "views":[pose(v) for v in views],"controllers":[hands[k] for k in sorted(hands)],
            "passthrough_declared":mode=="ar" and bool({"XR_FB_passthrough","XR_HTC_passthrough"}&set(ext)),
            "passthrough_active":False}


def console_handoff(platform):
    names={"playstation":"PlayStation","xbox":"Xbox","nintendo":"Nintendo"}
    if type(platform) is not str or platform not in names:raise ValueError("Invalid console target.")
    return {"platform":names[platform],"status":"official-sdk-handoff-required","requires_user_approval":True,
            "requires_platform_holder_access":True,"searched":False,"installed":False,
            "built":False,"certified":False}
