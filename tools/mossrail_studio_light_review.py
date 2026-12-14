"""Read-only review of actual rendered RGB plates and projected silhouette masks."""

import hashlib
from collections import Counter

from PIL import Image


def _rect(value, w, h):
    if (not isinstance(value,(tuple,list)) or len(value)!=4 or
            any(type(n) is not int for n in value)):
        raise ValueError("review region requires four integer bounds")
    a,b,c,d=value
    if not (0<=a<c<=w and 0<=b<d<=h):
        raise ValueError("review region is outside the image")
    return list(value)


def _dist(count):
    n=sum(count.values())
    if not n:
        return None
    queries=[(n*p+99)//100 for p in (10,50,90)]
    seen=0
    quantiles=[]
    for value,c in sorted(count.items()):
        seen+=c
        while len(quantiles)<3 and seen>=queries[len(quantiles)]:
            quantiles.append(value)
    return {"count":n,"p10":quantiles[0],"p50":quantiles[1],"p90":quantiles[2]}


def _vals(count):
    return [count.get(i,0) for i in range(256)]


def _lumas(im):
    # Encoded BT.709 luma, not linear photometric luminance or HDR exposure.
    raw=im.tobytes()
    step=3 if im.mode=="RGB" else 4
    if step==4 and set(raw[3::4])!={255}:
        raise ValueError("lighting plate must be composited and opaque")
    return bytes((2126*r+7152*g+722*b+5000)//10000
                 for r,g,b in zip(raw[0::step],raw[1::step],raw[2::step]))


def review(image, silhouette, *, roi, anchor=None, depth=None):
    """Report distribution and four-neighbor contrast on original pixels.

    Optional normalized or world depth values are caller-supplied; same unit
    must apply to subject/background and smaller is assumed closer.
    """
    if (not isinstance(image,Image.Image) or image.mode not in ("RGB","RGBA") or
            not isinstance(silhouette,Image.Image) or silhouette.mode not in ("1","L") or
            silhouette.size!=image.size or not 1<=image.width*image.height<=2_097_152):
        raise ValueError("expected same-size bounded RGB(A) plate and binary silhouette")
    w,h=image.size
    roi=_rect(roi,w,h)
    anchor=None if anchor is None else _rect(anchor,w,h)
    rawmask=silhouette.convert("L").tobytes()
    if set(rawmask)-{0,255}:
        raise ValueError("silhouette is not binary 0/255")
    lum=_lumas(image)
    all_luma=Counter(lum)
    foreground,background=Counter(),Counter()
    focus,context=Counter(),Counter()
    border=Counter()
    signed=0
    subject_lighter=0
    x0,y0,x1,y1=roi
    for y in range(h):
        for x in range(w):
            p=y*w+x
            val=lum[p]
            on=bool(rawmask[p])
            (foreground if on else background)[val]+=1
            if x0<=x<x1 and y0<=y<y1:
                (focus if on else context)[val]+=1
            if on:
                for j in ((p-1 if x else -1),(p+1 if x+1<w else -1),
                          (p-w if y else -1),(p+w if y+1<h else -1)):
                    if j>=0 and not rawmask[j]:
                        diff=val-lum[j]
                        border[abs(diff)]+=1
                        signed+=diff
                        subject_lighter+=diff>0
    f,c=_dist(focus),_dist(context)
    fglobal,bglobal=_dist(foreground),_dist(background)
    edges=_dist(border)
    depth_report=None
    if depth is not None:
        if not isinstance(depth,(tuple,list)) or len(depth)!=w*h:
            raise ValueError("depth must have one value or null per pixel")
        if len(depth)>262144:
            raise ValueError("depth review sample budget exceeded")
        ds,db=Counter(),Counter()
        for on,value in zip(rawmask,depth):
            if value is None:
                continue
            if type(value) not in (int,float) or not 0<=value<=1e12:
                raise ValueError("invalid depth sample")
            (ds if on else db)[value]+=1
        a,b=_dist(ds),_dist(db)
        depth_report={"subject":a,"background":b,"assumed_closer":"smaller",
                      "median_background_minus_subject":b["p50"]-a["p50"] if a and b else None,
                      "clear_gap_background_p10_minus_subject_p90":b["p10"]-a["p90"] if a and b else None}
    anchor_stats=None
    if anchor is not None:
        a,b,c0,d=anchor
        hist=Counter(v for y in range(b,d) for v in lum[y*w+a:y*w+c0])
        anchor_stats={"rect_xyxy":anchor,"luma":_dist(hist),
                      "mean_luma":sum(x*n for x,n in hist.items())/sum(hist.values())}
    return {"schema":"mossrail.studio-light-review/v1","size":[w,h],
            "samples":"opaque rendered RGB, encoded BT.709 luma",
            "image_mode":image.mode,"image_bytes_sha256":hashlib.sha256(image.tobytes()).hexdigest(),
            "mask_bytes_sha256":hashlib.sha256(rawmask).hexdigest(),
            "luma":{"histogram":_vals(all_luma),"stats":_dist(all_luma),
                    "near_black_le4":sum(all_luma[v] for v in range(5)),
                    "near_white_ge251":sum(all_luma[v] for v in range(251,256)),
                    "clipped_black_luma0":all_luma[0],"clipped_white_luma255":all_luma[255]},
            "focus":{"roi_xyxy":roi,"subject_roi":f,"background_roi":c,
                     "subject_global":fglobal,"background_global":bglobal,
                     "roi_median_signed_delta":f["p50"]-c["p50"] if f and c else None},
            "silhouette":{"bbox_xyxy":silhouette.getbbox(),"visible_pixels":rawmask.count(255),
                          "edge_abs_luma_delta":edges,
                          "edge_mean_signed_delta":signed/edges["count"] if edges else None,
                          "edge_subject_lighter_pixels":subject_lighter},
            "depth":depth_report,"anchor":anchor_stats}


def compare(before, after):
    """Compare paired rendered plates, evaluating only the same named ROI pixels."""
    if (not isinstance(before,dict) or not isinstance(after,dict) or
            before.get("schema")!="mossrail.studio-light-review/v1" or
            after.get("schema")!=before["schema"] or before.get("size")!=after.get("size") or
            not before.get("anchor") or not after.get("anchor") or
            before["anchor"]["rect_xyxy"]!=after["anchor"]["rect_xyxy"]):
        raise ValueError("continuity comparison requires same-sized reviews and identical anchor coordinates")
    a,b=before["anchor"],after["anchor"]
    return {"schema":"mossrail.studio-light-continuity/v1","anchor_xyxy":a["rect_xyxy"],
            "anchor_delta_after_minus_before":{k:b["luma"][k]-a["luma"][k] for k in ("p10","p50","p90")},
            "anchor_mean_delta_after_minus_before":b["mean_luma"]-a["mean_luma"],
            "camera_and_preset_verified":False,
            "scope":"encoded luma contrast; no physical lighting inference"}
