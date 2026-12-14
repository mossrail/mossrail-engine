"""Exact generated prop-sheet imports and deterministic 2D layer compositing."""
from hashlib import sha256
from mossrail_document import Fault

ROLES = ("roof", "canopy", "rail", "door", "bridge", "ramp", "curb", "parallax")
COVERS = {"roof", "canopy", "rail"}
MAX_PIXELS = 4 * 1024**2


def need(ok, msg):
    if not ok:
        raise Fault("MR_STUDIO_TILE_COMPOSITE", msg)


def rgba(image):
    from PIL import Image
    need(isinstance(image, Image.Image) and image.mode == "RGBA"
         and 0 < image.width <= 4096 and 0 < image.height <= 4096
         and image.width * image.height <= MAX_PIXELS, "Expected bounded decoded RGBA.")
    return image


def sha(image):
    return sha256(image.tobytes()).hexdigest()


def ints(value, n, lo=-100_000, hi=100_000):
    return type(value) in (list, tuple) and len(value) == n and all(
        type(v) is int and lo <= v <= hi for v in value)


def import_sheet(image, rects=None):
    """Crop each authored role at native resolution, using XYWH if supplied."""
    image = rgba(image)
    w, h = image.size
    need(w >= 4 and h >= 2 and w % 4 == 0 and h % 2 == 0,
         "Sheet must have an exact uniform four-column, two-row grid.")
    need(rects is None or type(rects) is dict and rects.keys() == set(ROLES),
         "Supply authored crop rectangles for all eight roles or omit them.")
    cells = {}
    reports = []
    cell_w, cell_h = w//4, h//2
    for i, role in enumerate(ROLES):
        x0, y0 = i%4*cell_w, i//4*cell_h
        rect = (x0,y0,cell_w,cell_h) if rects is None else rects[role]
        need(ints(rect,4,0,4096), "Invalid authored crop.")
        x,y,cw,ch = rect
        need(x0<=x and y0<=y and cw>0 and ch>0 and x+cw<=x0+cell_w and y+ch<=y0+cell_h,
             "Crop strays outside its role's sheet cell.")
        cell = image.crop((x,y,x+cw,y+ch))
        alpha = cell.getchannel("A")
        counts = alpha.histogram()
        need(0 < counts[0] < cw*ch, "Each prop must include both visible and fully transparent samples.")
        cells[role] = cell
        reports.append({"role":role,"rect_xywh":[x,y,cw,ch],"rgba_sha256":sha(cell),
                        "alpha_bounds_xyxy":list(alpha.getbbox()),"transparent_pixels":counts[0],
                        "partial_alpha_pixels":cw*ch-counts[0]-counts[255]})
    return cells, {"schema":"mossrail.studio-tile-props/v1","sheet_size":[w,h],
                   "sheet_rgba_sha256":sha(image),"crops":reports,"resampled":False}


def compose(canvas, props, spec):
    """Stage projected props and an actor without making any collision changes."""
    canvas = rgba(canvas)
    need(type(props) is dict and props.keys() <= set(ROLES) | {"transition-v","transition-h","transition-dot"} and bool(props), "Unknown or empty prop library.")
    for image in props.values():
        rgba(image)
    need(type(spec) is dict and {"camera","commands"} <= spec.keys() <= {"camera","commands","actor"}
         and ints(spec["camera"],2) and type(spec["commands"]) is list and len(spec["commands"]) <= 128,
         "Invalid projection request.")
    camera = spec["camera"]
    ids = set()
    common = {"id","at","layer","y_sort","height"}

    def row(data, actor=False):
        import re
        required = common | ({"image"} if actor else {"role","occludes"})
        optional = set() if actor else {"parallax"}
        need(type(data) is dict and required <= data.keys() <= required | optional and
             type(data["id"]) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",data["id"])
             and data["id"] not in ids and ints(data["at"],2) and
             ints([data["layer"],data["y_sort"],data["height"]],3) and data["height"] >= 0,
             "Invalid projected scene command.")
        ids.add(data["id"])
        if actor:
            image = rgba(data["image"]); role = "actor"; occludes = False
        else:
            role = data["role"]; occludes = data["occludes"]
            need(type(role) is str and role in props and type(occludes) is bool
                 and (not occludes or role in COVERS), "Invalid role or height occlusion flag.")
            image = props[role]
        factor = data.get("parallax",(1,1))
        need(ints(factor,2,0,4096) and 0 < factor[1] and factor[0] <= factor[1]
             and ("parallax" not in data or role == "parallax"), "Invalid rational parallax factor.")
        x,y = (data["at"][i] - camera[i]*factor[0]//factor[1] for i in range(2))
        return {"id":data["id"],"role":role,"image":image,"xy":(x,y),"layer":data["layer"],
                "y_sort":data["y_sort"],"height":data["height"],"occludes":occludes,"factor":list(factor)}

    items = [row(d) for d in spec["commands"]]
    actor = row(spec["actor"],True) if "actor" in spec else None
    sort = lambda r:(r["layer"],r["y_sort"],r["id"])
    items.sort(key=sort)
    covers = []

    def overlap(a,b):
        ax,ay=a["xy"]; bx,by=b["xy"]
        ar,br=a["image"],b["image"]
        x0,y0=max(ax,bx,0),max(ay,by,0)
        x1,y1=min(ax+ar.width,bx+br.width,canvas.width),min(ay+ar.height,by+br.height,canvas.height)
        if x1<=x0 or y1<=y0: return 0,0
        ap=ar.getchannel("A").crop((x0-ax,y0-ay,x1-ax,y1-ay)).tobytes()
        bp=br.getchannel("A").crop((x0-bx,y0-by,x1-bx,y1-by)).tobytes()
        return sum(bool(u and v) for u,v in zip(ap,bp)),sum(bool(u==255 and v) for u,v in zip(ap,bp))

    if actor:
        before,after=[],[]
        for r in items:
            shared,opaque = overlap(r,actor)
            allowed = r["occludes"] and r["height"] > actor["height"]
            upper = allowed if shared and r["role"] in COVERS else sort(r) >= sort(actor)
            (after if upper else before).append(r)
            if shared:
                covers.append({"id":r["id"],"alpha_overlap_pixels":shared,"cover_allowed":allowed,
                               "cover_pixels":shared if upper else 0,"opaque_cover_pixels":opaque if upper else 0})
        items=before+[actor]+after
    out=canvas.copy()
    details=[]
    for r in items:
        image=r["image"]; x,y=r["xy"]
        x0,y0=max(0,x),max(0,y); x1,y1=min(out.width,x+image.width),min(out.height,y+image.height)
        if x1>x0 and y1>y0:
            out.alpha_composite(image.crop((x0-x,y0-y,x1-x,y1-y)),dest=(x0,y0))
        details.append({"id":r["id"],"role":r["role"],"layer":r["layer"],"y_sort":r["y_sort"],
                        "height":r["height"],"screen_xy":[x,y],"parallax":r["factor"],
                        "clip_xyxy":[x0,y0,x1,y1] if x1>x0 and y1>y0 else None})
    return out, {"schema":"mossrail.studio-tile-composite/v1","size":list(out.size),
                 "rgba_sha256":sha(out),"draw_order":[r["id"] for r in items],"projected":details,
                 "actor_overlap":covers,"collision_changed":False,"resampled":False}
