"""Separable, depth/ID-gated screen-space subsurface diffusion of a linear diffuse AOV.

This models a projected diffusion profile, not optical transport in a volume
or diffusion on hidden/back-facing geometry. Inputs come from the same view.
"""
from array import array
import math
import struct

from mossrail_document import Fault

MAX_PIXELS = 1024*1024
MAX_TAPS = 24*1024*1024
RGBA = struct.Struct("<4e")
RGB = struct.Struct("<3e")


def _require(ok, msg):
    if not ok:
        raise Fault("MR_RENDER3D_SUBSURFACE", msg)


def _num(x, lo, hi):
    return type(x) in (float,int) and lo<=x<=hi and math.isfinite(x)


def _image(frame, expected=None):
    _require(type(frame) is dict and frame.get("rows", "bottom-up")=="bottom-up",
             "Subsurface frames must be bottom-up.")
    size=frame.get("size")
    _require(type(size) in (list,tuple) and len(size)==2 and
             all(type(x) is int and 1<=x<=2048 for x in size) and size[0]*size[1]<=MAX_PIXELS,
             "Invalid subsurface dimensions.")
    size=tuple(size)
    _require(expected is None or expected==size,"Diffuse AOV dimensions do not match the lit frame.")
    raw=frame.get("rgba16f_le")
    _require(type(raw) is bytes and len(raw)==size[0]*size[1]*8 and
             all(0<=r<=65504 and 0<=g<=65504 and 0<=b<=65504 and 0<=a<=1
                 for r,g,b,a in struct.iter_unpack("<4e",raw)),
             "Expected finite, nonnegative linear half-float samples with normalized alpha.")
    return size,raw


def _profile(profile, pixels):
    _require(type(profile) is dict and profile.keys()=={"radius","sigmas","strength","depth_threshold"},
             "Unexpected subsurface profile fields.")
    r,s,k,d=(profile[key] for key in ("radius","sigmas","strength","depth_threshold"))
    _require(type(r) is int and 0<=r<=12 and type(s) in (list,tuple) and len(s)==3 and
             all(_num(x,0,12) for x in s) and _num(k,0,1) and _num(d,0,1),
             "Invalid subsurface radius, Gaussian sigma, strength or depth threshold.")
    _require(k==0 or r==0 or not any(s) or pixels*4*r<=MAX_TAPS,
             "Subsurface diffusion exceeds the bounded sample budget.")
    return r, tuple(s), k, d


def _kernel(radius, sigmas):
    return [(1.,1.,1.)]+[
        tuple(math.exp(-.5*(i/s)*(i/s)) if s>0 else 0. for s in sigmas)
        for i in range(1,radius+1)]


def _pass(source, ids, depth, width, height, radius, weights, threshold, horizontal):
    out = array("f", source)
    taps = 0
    stride = 1 if horizontal else width
    for p,obj in enumerate(ids):
        if obj==0 or depth[p]==1:
            continue
        center = p*3
        accum = [source[center],source[center+1],source[center+2]]
        weight_sum = [1.,1.,1.]
        coordinate = p % width if horizontal else p // width
        length = width if horizontal else height
        for sign, room in ((-1,coordinate),(1,length-1-coordinate)):
            for distance in range(1,min(radius,room)+1):
                q = p+sign*distance*stride
                # Do not bridge silhouettes/holes or cross a sharp depth
                # discontinuity, even if the same object returns farther on.
                if ids[q]!=obj or depth[q]==1 or abs(depth[q]-depth[p])>threshold:
                    break
                taps += 1
                for c, w in enumerate(weights[distance]):
                    accum[c] += w*source[q*3+c]
                    weight_sum[c] += w
        for c in range(3):
            out[center+c] = accum[c]/weight_sum[c]
    return out,taps


def resolve(frame, diffuse, profile):
    """Resolve lit + strength*(filteredDiffuse - originalDiffuse); preserve final alpha bytes."""
    (width,height), lit = _image(frame)
    pixels=width*height
    radius,sigmas,strength,threshold=_profile(profile,pixels)
    _, aov=_image(diffuse,(width,height))
    depth, ids_raw=frame.get("depth"), frame.get("object_ids_le")
    _require(type(depth) in (list,tuple) and len(depth)==pixels and all(_num(d,0,1) for d in depth) and
             type(ids_raw) is bytes and len(ids_raw)==pixels*4,
             "Missing same-frame object IDs or normalized forward depth.")
    if "object_ids_le" in diffuse:
        _require(diffuse["object_ids_le"]==ids_raw,"Diffuse AOV object IDs differ from the lit frame.")
    if "depth" in diffuse:
        _require(diffuse["depth"]==depth,"Diffuse AOV depth differs from the lit frame.")
    ids=array("I",(v for v, in struct.iter_unpack("<I",ids_raw)))
    object_pixels=sum(v!=0 and depth[i]!=1 for i,v in enumerate(ids))
    changed=[0,0,0]
    altered=0
    taps_x=taps_y=0
    result=lit
    if strength and radius and any(sigmas) and object_pixels:
        source=array("f",(v for sample in struct.iter_unpack("<4e",aov) for v in sample[:3]))
        kernel=_kernel(radius,sigmas)
        horizontal,taps_x=_pass(source,ids,depth,width,height,radius,kernel,threshold,True)
        filtered,taps_y=_pass(horizontal,ids,depth,width,height,radius,kernel,threshold,False)
        out=bytearray(lit)
        for i,obj in enumerate(ids):
            if obj==0 or depth[i]==1:
                continue
            start=i*3
            if all(filtered[start+c]==source[start+c] for c in range(3)):
                continue
            original=RGB.unpack_from(lit,i*8)
            color=[min(65504.,max(0.,original[c]+strength*(filtered[start+c]-source[start+c])))
                   for c in range(3)]
            RGB.pack_into(out,i*8,*color)
            count=0
            for c in range(3):
                k=i*8+c*2
                if out[k:k+2]!=lit[k:k+2]:
                    changed[c]+=1
                    count+=1
            altered += bool(count)
        result=bytes(out)
    return {**frame,"rows":"bottom-up","rgba16f_le":result,
            "subsurface":{"model":"separable-gaussian-diffuse-aov-screen-space",
                          "gating":"contiguous-same-object-id-and-forward-depth",
                          "resolve":"lit+strength*(filtered-diffuse-original-diffuse)",
                          "radius":radius,"sigmas":list(sigmas),"strength":strength,
                          "depth_threshold":threshold,"object_pixels":object_pixels,
                          "changed_pixels":altered,"changed_channels_rgb":changed,
                          "accepted_taps":{"horizontal":taps_x,"vertical":taps_y}}}
