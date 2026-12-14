"""Exact authored surface regions, decal edit masks, and verified periodic texture assets."""
from hashlib import sha256
import re

from mossrail_document import Fault

MAX_PIXELS = 8 * 1024**2


def need(ok, msg):
    if not ok:
        raise Fault("MR_STUDIO_SURFACE_ATLAS", msg)


def shape(image):
    from PIL import Image
    need(isinstance(image, Image.Image) and image.mode == "RGBA"
         and 1 <= image.width <= 8192 and 1 <= image.height <= 8192
         and image.width*image.height <= MAX_PIXELS, "Expected bounded decoded RGBA.")
    return image.size


def coords(value, size):
    return type(value) in (list, tuple) and len(value) == size and all(type(v) is int for v in value)


def digest(image):
    return sha256(image.tobytes()).hexdigest()


def import_regions(image, rects):
    w,h = shape(image)
    need(type(rects) is dict and len(rects) == 3, "Expected three authored region names and rectangles.")
    width_sets = []
    out, rows = {}, []
    need(all(type(k) is str and re.fullmatch(r"[a-z][a-z0-9_-]{0,47}",k) for k in rects),
         "Invalid surface region ID.")
    for id, xywh in sorted(rects.items()):
        need(coords(xywh,4), "Rectangles use integer XYWH.")
        x,y,rw,rh = xywh
        need(x>=0 and y>=0 and rw>0 and rh>0 and x+rw<=w and y+rh<=h, "Crop outside image bounds.")
        box=(x,y,x+rw,y+rh)
        need(not any(x<b[2] and box[2]>b[0] and y<b[3] and box[3]>b[1] for b in width_sets),
             "Authored surface regions overlap.")
        width_sets.append(box)
        px=image.crop(box)
        out[id]=px
        rows.append({"id":id,"rect_xywh":list(xywh),"rgba_sha256":digest(px),"size":[rw,rh]})
    return out, {"schema":"mossrail.studio-surface-regions/v1","source_rgba_sha256":digest(image),
                 "size":[w,h],"regions":rows,"resampled":False}


def apply_decal(base, decal, at):
    from PIL import Image
    w,h=shape(base); dw,dh=shape(decal)
    need(coords(at,2),"Expected integer decal origin.")
    x,y=at
    need(0<=x<=w-dw and 0<=y<=h-dh,"Decal must fit base at authored origin.")
    region=base.crop((x,y,x+dw,y+dh))
    blended=Image.alpha_composite(region,decal)
    alpha=decal.getchannel("A")
    potential=alpha.point([0]+[255]*255)
    # Select the blended pixel without a second blend and never overwrite hidden
    # RGBA under a zero-alpha decal texel.
    out=base.copy()
    out.paste(blended,(x,y),potential)
    base_raw,out_raw=base.tobytes(),out.tobytes()
    eligible=Image.new("L",(w,h))
    eligible.paste(potential,(x,y))
    flags=eligible.tobytes()
    changed=bytearray(w*h); actual=outside=0
    for index,flag in enumerate(flags):
        i=4*index
        if base_raw[i:i+4]!=out_raw[i:i+4]:
            actual+=1; outside+=not flag; changed[index]=255
    need(outside==0,"Decal altered pixels outside its explicit alpha support.")
    mask=Image.frombytes("L",(w,h),bytes(changed))
    return out,mask,{"schema":"mossrail.studio-surface-decal/v1","rect_xywh":[x,y,dw,dh],
                     "base_rgba_sha256":sha256(base_raw).hexdigest(),"decal_rgba_sha256":digest(decal),
                     "rgba_sha256":sha256(out_raw).hexdigest(),"mask_sha256":digest(mask),
                     "eligible_pixels":flags.count(255),"changed_pixels":actual,
                     "unmasked_changed_pixels":outside,"changed_bounds_xyxy":mask.getbbox()}


def build_atlas(regions,padding=2):
    from PIL import Image
    need(type(regions) is dict and 1<=len(regions)<=32 and
         all(type(k) is str and re.fullmatch(r"[a-z][a-z0-9_-]{0,47}",k) for k in regions)
         and type(padding) is int and padding==2, "A texture atlas requires an exact two-pixel extrusion.")
    sizes={id:shape(v) for id,v in regions.items()}
    width=sum(w+2*padding for w,_ in sizes.values())
    height=max(h+2*padding for _,h in sizes.values())
    need(width<=8192 and height<=8192 and width*height<=MAX_PIXELS,"Atlas exceeds texture budget.")
    out=Image.new("RGBA",(width,height))
    x=0; strips=[]; mismatches=0
    for id,im in sorted(regions.items()):
        w,h=sizes[id]
        sx,sy=x+padding,padding
        out.paste(im,(sx,sy))
        # Integer extrusion of exact source edge/corner objects; no color interpolation.
        for d in range(padding):
            out.paste(im.crop((0,0,1,h)),(x+d,sy))
            out.paste(im.crop((w-1,0,w,h)),(sx+w+d,sy))
        first=out.crop((x,sy,x+w+2*padding,sy+1))
        last=out.crop((x,sy+h-1,x+w+2*padding,sy+h))
        for d in range(padding):
            out.paste(first,(x,d))
            out.paste(last,(x,sy+h+d))
        crop=out.crop((sx,sy,sx+w,sy+h))
        need(crop.tobytes()==im.tobytes(),"Atlas interior differs from source.")
        for py in range(h+2*padding):
            for px in range(w+2*padding):
                if padding<=px<padding+w and padding<=py<padding+h:
                    continue
                ix=max(0,min(w-1,px-padding)); iy=max(0,min(h-1,py-padding))
                mismatches+=out.getpixel((x+px,py))!=im.getpixel((ix,iy))
        strips.append({"id":id,"rect_xywh":[sx,sy,w,h],"padded_rect_xywh":[x,0,w+2*padding,h+2*padding],
                       "rgba_sha256":digest(crop)})
        x+=w+2*padding
    need(mismatches==0,"Extruded border differs from exact clamped edge samples.")
    return out,{"schema":"mossrail.studio-surface-atlas/v1","size":[width,height],
                "padding":padding,"strips":strips,"extrusion_mismatches":mismatches,"rgba_sha256":digest(out)}


def periodic_tile(image,repeat=(2,2)):
    from PIL import Image
    w,h=shape(image)
    need(coords(repeat,2) and all(2<=n<=8 for n in repeat),"Require repeated tile in both dimensions (2..8).")
    rx,ry=repeat
    need(w*rx<=8192 and h*ry<=8192 and w*h*rx*ry<=MAX_PIXELS,"Periodic texture exceeds canvas bounds.")
    out=Image.new("RGBA",(w*rx,h*ry))
    source_raw=image.tobytes()
    for y in range(ry):
        for x in range(rx):
            out.paste(image,(x*w,y*h))
    interior_delta_pixels=0
    for ty in range(ry):
        for tx in range(rx):
            observed=out.crop((tx*w,ty*h,(tx+1)*w,(ty+1)*h)).tobytes()
            if observed!=source_raw:
                interior_delta_pixels+=sum(observed[i:i+4]!=source_raw[i:i+4] for i in range(0,len(observed),4))
    def seam(spans):
        bad=total=largest=0
        for a,b in spans:
            d=max(abs(u-v) for u,v in zip(a,b)); bad+=d>0; total+=1; largest=max(largest,d)
        return {"samples":total,"mismatched_pixels":bad,"max_channel_delta":largest}
    ow,oh=out.size
    x_seam=seam((out.getpixel((x-1,y)),out.getpixel((x,y)))
                for x in range(w,ow,w) for y in range(oh))
    y_seam=seam((out.getpixel((x,y-1)),out.getpixel((x,y)))
                for y in range(h,oh,h) for x in range(ow))
    return out,{"schema":"mossrail.studio-surface-periodic/v1","tile_size":[w,h],"size":[ow,oh],
                "repeat":[rx,ry],"rgba_sha256":digest(out),"interior_delta_pixels":interior_delta_pixels,
                "seams":{"x":x_seam,"y":y_seam},
                "opposite_edges_exact":not (x_seam["mismatched_pixels"] or y_seam["mismatched_pixels"]),
                "method":"exact-modulo-repeat-no-blending"}
