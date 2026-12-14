"""Composite authored VFX textures and bounded scene-color ripples, without file I/O."""
from hashlib import sha256
from math import isqrt
import re

from mossrail_document import Fault

MAX_PIXELS = 4 * 1024**2
LAYERS = ("decals", "ripples", "trails", "particles")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")


def need(ok,msg):
    if not ok:
        raise Fault("MR_STUDIO_VFX_LAYERS",msg)


def identifier(v):
    return type(v) is str and ID.fullmatch(v) is not None


def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def point(v):
    return type(v) in (list,tuple) and len(v)==2 and all(integer(i,-8192,8192) for i in v)


def rgba(image):
    from PIL import Image
    return isinstance(image,Image.Image) and image.mode=="RGBA" and (
        0<image.width<=4096 and 0<image.height<=4096 and image.width*image.height<=MAX_PIXELS
    )


def composite_stamp(out, texture, at, opacity):
    x,y=at
    w,h=out.size
    x0,y0=max(0,x),max(0,y)
    x1,y1=min(w,x+texture.width),min(h,y+texture.height)
    if x1<=x0 or y1<=y0 or opacity==0:
        return 0
    sprite=texture.crop((x0-x,y0-y,x1-x,y1-y))
    alpha=sprite.getchannel("A")
    if opacity!=1_000_000:
        alpha=alpha.point([(v*opacity+500_000)//1_000_000 for v in range(256)])
        sprite.putalpha(alpha)
    # Select only actual alpha support after source-over to keep untouched hidden RGB.
    src=out.crop((x0,y0,x1,y1))
    from PIL import Image
    mixed=Image.alpha_composite(src,sprite)
    out.paste(mixed,(x0,y0),alpha.point([0]+[255]*255))
    return (x1-x0)*(y1-y0)-alpha.histogram()[0]


def nearest_ratio(n,d):
    return (1 if n>=0 else -1)*((abs(n)+d//2)//d)


def refract(out,center,radius,width,shift):
    cx,cy=center
    ow,oh=out.size
    reach=radius+width
    x0,y0,x1,y1=max(0,cx-reach),max(0,cy-reach),min(ow,cx+reach+1),min(oh,cy+reach+1)
    if x1<=x0 or y1<=y0 or shift==0:
        return 0
    original=out.copy()
    src=original.load(); dst=out.load()
    affected=0
    for y in range(y0,y1):
        for x in range(x0,x1):
            dx,dy=x-cx,y-cy
            if dx==dy==0:
                continue
            # Fixed-point pixel radii (1/256 units); radial triangular envelope.
            distance=isqrt((dx*dx+dy*dy)<<16)
            bell=(width<<8)-abs(distance-(radius<<8))
            if bell<=0:
                continue
            divisor=width*distance
            sx=max(0,min(ow-1,x+nearest_ratio(shift*bell*dx,divisor)))
            sy=max(0,min(oh-1,y+nearest_ratio(shift*bell*dy,divisor)))
            if (sx,sy)!=(x,y):
                dst[x,y]=src[sx,sy]
                affected+=1
    return affected


def compose(scene,assets,spec):
    need(rgba(scene) and type(assets) is dict and len(assets)<=32 and
         all(identifier(k) and rgba(v) for k,v in assets.items()),"Expected bounded RGBA scene and texture library.")
    need(type(spec) is dict and spec.keys()<=set(LAYERS),"Invalid VFX layer fields.")
    staged={}
    ids=set()
    stamp_area=0
    for kind in LAYERS:
        rows=spec.get(kind,[])
        need(type(rows) is list and len(rows)<=(8 if kind=="ripples" else 64),"VFX layer count exceeds limit.")
        staged[kind]=rows
        for row in rows:
            need(type(row) is dict and identifier(row.get("id")) and row["id"] not in ids,
                 "VFX command IDs must be unique.")
            ids.add(row["id"])
            if kind=="ripples":
                need(row.keys()=={"id","center","radius","width","shift"} and point(row["center"])
                     and integer(row["radius"],1,256) and integer(row["width"],1,64)
                     and integer(row["shift"],-24,24),"Invalid bounded ripple description.")
            else:
                k="points" if kind=="trails" else "at"
                fields={"id","asset",k}
                need(fields<=row.keys()<=fields|{"opacity_ppm"} and identifier(row["asset"])
                     and row["asset"] in assets and integer(row.get("opacity_ppm",1_000_000),0,1_000_000),
                     "Invalid texture stamp or opacity.")
                if kind=="trails":
                    need(type(row[k]) is list and 1<=len(row[k])<=32 and all(point(p) for p in row[k]),
                         "Invalid bounded trail points.")
                else:
                    need(point(row[k]),"Stamp origin must be an integer point.")
                v=assets[row["asset"]]
                stamp_area+=v.width*v.height*(len(row[k]) if k=="points" else 1)
    need(stamp_area<=32*1024**2,"Total particle/trail texture work exceeds budget.")
    out=scene.copy()
    reports=[]
    projected=[]
    before=scene.tobytes()
    original=sha256(before).hexdigest()
    for kind in LAYERS:
        for row in staged[kind]:
            if kind=="ripples":
                count=refract(out,row["center"],row["radius"],row["width"],row["shift"])
                item={"id":row["id"],"kind":kind,"resampled_pixels":count}
            else:
                img=assets[row["asset"]]; op=row.get("opacity_ppm",1_000_000)
                ats=row["points"] if kind=="trails" else [row["at"]]
                count=sum(composite_stamp(out,img,at,op*(i+1)//len(ats)) for i,at in enumerate(ats))
                item={"id":row["id"],"kind":kind,"asset":row["asset"],
                      "nonzero_alpha_samples":count,"stamps":len(ats)}
            projected.append(item)
        after=out.tobytes()
        changed=0 if before==after else sum(before[i:i+4]!=after[i:i+4] for i in range(0,len(after),4))
        reports.append({"layer":kind,"commands":len(staged[kind]),"changed_pixels":changed,
                        "rgba_sha256":sha256(after).hexdigest()})
        before=after
    return out,{"schema":"mossrail.studio-vfx-layers/v1","size":list(out.size),
                "source_rgba_sha256":original,"rgba_sha256":reports[-1]["rgba_sha256"],
                "layers":reports,"commands":projected,"order":list(LAYERS),
                "refraction":"bounded nearest scene-color radial ring",
                "new_raster_art_drawn":False}
