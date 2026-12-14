"""Depth-tested CPU composition of same-view bottom-up RGBA16F readbacks.

Thin glass/water reflect via Schlick and transmit lower layers or a safe
offset opaque sample. Refraction is a bounded, nearest, screen-space offset
derived from a view-space normal and IOR, not ray tracing or a volume model.
"""
import math
import struct

from mossrail_document import Fault

MAX_PIXELS = 1024 * 1024
MAX_SAMPLES = 3 * MAX_PIXELS
MAX_LAYERS = 8
HALF4 = struct.Struct("<4e")
MODES = ("blend", "glass", "water")


def _require(ok, msg):
    if not ok:
        raise Fault("MR_RENDER3D_OPTICAL", msg)


def _num(x, lo, hi):
    return type(x) in (float, int) and lo <= x <= hi and math.isfinite(x)


def _vec(x, n, lo, hi):
    return type(x) in (list, tuple) and len(x) == n and all(_num(v, lo, hi) for v in x)


def _frame(value, expected=None):
    _require(type(value) is dict and value.get("rows", "bottom-up") == "bottom-up",
             "Optical frames must be bottom-up readbacks.")
    size = value.get("size")
    _require(type(size) in (list, tuple) and len(size) == 2 and
             all(type(d) is int and 1 <= d <= 2048 for d in size) and
             size[0]*size[1] <= MAX_PIXELS, "Invalid optical frame dimensions.")
    size = tuple(size)
    if expected is not None:
        _require(size == expected, "Optical frames must share the same target dimensions and view.")
    return size


def _buffers(frame, pixels):
    raw = frame.get("rgba16f_le")
    depth = frame.get("depth", frame.get("normalized_forward_z_bottom_up"))
    _require(type(raw) is bytes and len(raw) == pixels*8 and
             type(depth) in (list, tuple) and len(depth) == pixels and
             all(_num(d,0,1) for d in depth), "Invalid RGBA16F bytes or forward normalized depth.")
    if "depth" in frame and "normalized_forward_z_bottom_up" in frame:
        _require(depth == frame["normalized_forward_z_bottom_up"], "Conflicting optical depth buffers.")
    _require(all(0 <= r <= 65504 and 0 <= g <= 65504 and 0 <= b <= 65504 and 0 <= a <= 1
                 for r,g,b,a in struct.iter_unpack("<4e",raw)), "RGBA16F samples must be finite, nonnegative, and have normalized alpha.")
    return raw, depth


def _round(x):
    return math.floor(x+.5) if x>=0 else math.ceil(x-.5)


def _material(data):
    fields={"kind","alpha","tint","transmission","ior","normal","refraction_px"}
    _require(type(data) is dict and {"kind"} <= data.keys() <= fields and data["kind"] in MODES,
             "Unknown optical material settings.")
    kind=data["kind"]
    alpha,tint=data.get("alpha",1),data.get("tint",(1,1,1))
    _require(_num(alpha,0,1) and _vec(tint,3,0,1), "Invalid opacity or linear tint.")
    if kind=="blend":
        _require(data.keys()<={"kind","alpha","tint"}, "Simple alpha blend has no optical interface settings.")
        return kind, alpha, tint, 0, (0,0)
    tran=data.get("transmission",1)
    ior=data.get("ior",1.333 if kind=="water" else 1.5)
    normal=data.get("normal",(0,0,1))
    strength=data.get("refraction_px",0)
    _require(_num(tran,0,1) and _num(ior,1,3) and _vec(normal,3,-1,1) and _num(strength,0,16),
             "Invalid dielectric material coefficients.")
    magnitude=math.hypot(*normal)
    _require(magnitude>1e-8, "Optical interface normal cannot be zero.")
    normal=[v/magnitude for v in normal]
    if normal[2]<0:
        normal=[-v for v in normal]
    cosi=min(1,normal[2])
    f0=((ior-1)/(ior+1))**2
    fresnel=0 if ior==1 else f0+(1-f0)*(1-cosi)**5
    eta=1/ior
    k=max(0,1-eta*eta*(1-cosi*cosi))
    lateral=eta*cosi-math.sqrt(k)
    offset=tuple(_round(lateral*normal[i]*strength) for i in range(2))
    return kind, alpha, tint, tran*(1-fresnel), offset


def compose(opaque, layers):
    """Composite caller-aligned frames; original opaque depth and metadata are preserved.

    At equal depth the opaque buffer wins. For equal transparent depths,
    later input layers are in front. Per-frame alpha is multiplied by the
    material's alpha; alpha=0 or depth=1 denotes no overlay fragment.
    """
    width,height=_frame(opaque)
    pixels=width*height
    _require(type(layers) in (list,tuple) and len(layers)<=MAX_LAYERS and
             pixels*(len(layers)+1)<=MAX_SAMPLES, "Optical layers exceed the execution budget.")
    base, opaque_depth=_buffers(opaque,pixels)
    inputs=[]
    for layer in layers:
        _require(type(layer) is dict and layer.keys()=={"frame","material"}, "Invalid optical layer.")
        frame=layer["frame"]
        _frame(frame,(width,height))
        raw,depth=_buffers(frame,pixels)
        inputs.append((raw,depth,_material(layer["material"])))
    out=bytearray(base)
    counts={"fragments":0,"occluded_fragments":0,"refraction_samples":0,"refraction_fallbacks":0,
            "pixels_composited":0,"by_kind":{k:0 for k in MODES}}
    for idx in range(pixels):
        pos=8*idx
        fragments=[]
        for i,(raw,depth,material) in enumerate(inputs):
            z=depth[idx]
            if z==1 or material[1]==0:
                continue
            r,g,b,a=HALF4.unpack_from(raw,pos)
            if a==0:
                continue
            if z>=opaque_depth[idx]:
                counts["occluded_fragments"]+=1
                continue
            fragments.append((-z,i,(r,g,b),a*material[1],material))
        if not fragments:
            continue
        counts["pixels_composited"]+=1
        r,g,b,a=HALF4.unpack_from(base,pos)
        behind=(r*a,g*a,b*a,a)
        for neg_z,_,surface,coverage,material in sorted(fragments):
            kind,_,tint,transmission,(dx,dy)=material
            counts["fragments"]+=1
            counts["by_kind"][kind]+=1
            transmitted=behind
            if transmission>0 and (dx or dy):
                x,y=idx%width+dx,idx//width+dy
                target=y*width+x
                if 0<=x<width and 0<=y<height and opaque_depth[target]>-neg_z:
                    r,g,b,a=HALF4.unpack_from(base,8*target)
                    transmitted=(r*a,g*a,b*a,a)
                    counts["refraction_samples"]+=1
                else:
                    counts["refraction_fallbacks"]+=1
            uncovered=1-coverage
            passed=coverage*transmission
            surface_weight=coverage-passed
            rgb=tuple(behind[c]*uncovered + (surface[c]*tint[c] if kind=="blend" else surface[c])*surface_weight
                      + transmitted[c]*tint[c]*passed for c in range(3))
            behind=(*rgb, behind[3]*uncovered+surface_weight+transmitted[3]*passed)
        a=behind[3]
        rgb=tuple(max(0.0,min(65504.0,v/a)) for v in behind[:3]) if a>0 else (0,0,0)
        HALF4.pack_into(out,pos,*rgb,max(0.0,min(1.0,a)))
    return {**opaque,"rows":"bottom-up","rgba16f_le":bytes(out),
            "optical":{"model":"depth-sorted-linear-screen-space","depth_model":"same-view-normalized-forward-z",
                       "refraction_model":"offset-opaque-only-no-rays","layers":len(inputs),**counts}}
