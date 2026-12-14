"""Extract a declared 4×4 RGBA sheet without resampling or inventing contacts."""

import hashlib
from PIL import Image

ROLES = tuple(f"idle-{direction}" for direction in ("right", "down", "up", "left")) + tuple(
    f"{action}-{index}" for action in ("walk", "run", "attack") for index in range(4)
)


def _pixel(value, size):
    if (not isinstance(value, (list, tuple)) or len(value) != 2 or
            any(type(v) is not int or not 0 <= v < n for v, n in zip(value, size))):
        raise ValueError("sprite marker must be a cell-local integer pixel")
    return list(value)


def _span(values):
    return max(values)-min(values) if values else None


def inspect_sheet(image, *, markers=None, trim=False, inset=0, max_baseline_drift=2,
                  allow_outer_trim=False, boxes=None):
    """Return decoded crops and metrics; source/trim rectangles are half-open.

    Markers use coordinates inside the equal cell after inset and before alpha
    trimming. Missing feet are not inferred. An opaque sheet can be cropped
    but cannot provide a trustworthy alpha silhouette or baseline.
    """
    if not isinstance(image, Image.Image) or image.mode != "RGBA":
        raise ValueError("sprite sheet requires a decoded RGBA image")
    if (type(trim) is not bool or type(allow_outer_trim) is not bool or
            type(inset) is not int or not 0 <= inset <= 96):
        raise ValueError("invalid crop options")
    if type(max_baseline_drift) is not int or not 0 <= max_baseline_drift <= 128:
        raise ValueError("invalid baseline drift limit")
    w,h = image.size
    if min(w,h)<32 or max(w,h)>4096 or w*h>8_388_608:
        raise ValueError("4x4 sheet dimensions outside bounds")
    if boxes is not None:
        if (not isinstance(boxes, dict) or boxes.keys() != set(ROLES) or
                inset or allow_outer_trim):
            raise ValueError("authored boxes require all roles and no inset/outer trim")
        validated = []
        for role in ROLES:
            box = boxes[role]
            if (not isinstance(box, (list, tuple)) or len(box) != 4 or
                    any(type(v) is not int for v in box)):
                raise ValueError("authored box needs four integer coordinates")
            a,b,c,d = box
            if not (0 <= a <= c-4 <= w-4 and 0 <= b <= d-4 <= h-4):
                raise ValueError("authored box outside source or smaller than 4x4")
            if any(a<r and l<c and b<z and t<d for l,t,r,z in validated):
                raise ValueError("authored boxes overlap")
            validated.append(list(box))
    if boxes is None and (w%4 or h%4) and not allow_outer_trim:
        raise ValueError("4x4 sheet dimensions must divide evenly without opt-in outer trim")
    cw,ch = w//4,h//4
    ox,oy = (w%4)//2,(h%4)//2
    if min(cw,ch)-2*inset<4:
        raise ValueError("inset leaves too few pixels")
    markers = {} if markers is None else markers
    if not isinstance(markers, dict) or not markers.keys() <= set(ROLES):
        raise ValueError("unknown sprite marker role")
    results, frames = {}, {}
    for i, role in enumerate(ROLES):
        y,x = divmod(i,4)
        box = (validated[i] if boxes is not None else
               [ox+x*cw+inset,oy+y*ch+inset,ox+(x+1)*cw-inset,oy+(y+1)*ch-inset])
        cell = image.crop(box)
        alpha = cell.getchannel("A")
        visible = alpha.point([0]*128+[255]*128)
        box_alpha = visible.getbbox()
        hist = visible.histogram()
        if box_alpha is None:
            raise ValueError(f"empty sprite sheet cell: {role}")
        measurable = hist[0] > 0
        piv = [(box_alpha[0]+box_alpha[2]-1)//2, box_alpha[3]-1] if measurable else None
        feet = {"left":None,"right":None}
        if role in markers:
            row = markers[role]
            if not isinstance(row, dict) or row.keys() != {"pivot","feet"}:
                raise ValueError(f"invalid sprite markers for {role}")
            piv = _pixel(row["pivot"], cell.size)
            if not isinstance(row["feet"],dict) or row["feet"].keys() != feet.keys():
                raise ValueError(f"invalid sprite feet for {role}")
            for side, marker in row["feet"].items():
                if marker is None:
                    continue
                px,py = _pixel(marker,cell.size)
                if not measurable or not any(
                    visible.getpixel((xx,yy)) for yy in range(max(0,py-1),min(cell.height,py+2))
                    for xx in range(max(0,px-1),min(cell.width,px+2))
                ):
                    raise ValueError(f"{role} {side} marker lacks nearby alpha foreground")
                feet[side] = [px,py]
            if feet["left"] is not None and feet["left"] == feet["right"]:
                raise ValueError(f"{role} feet must identify separate pixels")
        # Trim bounds preserve even low-alpha antialiasing and authored anchors.
        exactly = alpha.getbbox()
        keep = list(exactly) if trim else [0,0,*cell.size]
        if trim:
            for v in (piv, *feet.values()):
                if v is not None:
                    keep = [min(keep[0],v[0]),min(keep[1],v[1]),
                            max(keep[2],v[0]+1),max(keep[3],v[1]+1)]
        crop = cell.crop(tuple(keep))
        byte_src = image.crop((box[0]+keep[0],box[1]+keep[1],
                               box[0]+keep[2],box[1]+keep[3])).tobytes()
        if byte_src != crop.tobytes():
            raise RuntimeError("sprite extraction changed source pixels")
        shift = lambda mark: None if mark is None else [mark[0]-keep[0],mark[1]-keep[1]]
        frames[role] = {
            "row":y,"column":x,"source_cell_xyxy":box,"trim_cell_xyxy":keep,
            "source_crop_xyxy":[box[0]+keep[0],box[1]+keep[1],box[0]+keep[2],box[1]+keep[3]],
            "native_size":list(cell.size),"output_size":list(crop.size),
            "alpha_bbox_xyxy":list(box_alpha) if measurable else None,
            "silhouette_baseline_y":box_alpha[3]-1 if measurable else None,
            "pivot_origin":"authored" if role in markers else "derived-alpha" if measurable else None,
            "native_pivot":piv,"pivot":shift(piv),
            "native_feet":feet,"feet":{k:shift(v) for k,v in feet.items()},
            "rgba_sha256":hashlib.sha256(byte_src).hexdigest(),
        }
        results[role] = crop

    baselines = {}
    for n, action in enumerate(("idle","walk","run","attack")):
        group = [frames[r] for r in ROLES[n*4:n*4+4]]
        # Use a common source-space y within each row when boxes vary by frame.
        origin_y = lambda row: row["source_cell_xyxy"][1] if boxes is not None else 0
        raw = [None if row["silhouette_baseline_y"] is None else
               origin_y(row)+row["silhouette_baseline_y"] for row in group]
        contact = [origin_y(row)+max(p[1] for p in row["native_feet"].values() if p is not None)
                   for row in group if any(row["native_feet"].values())]
        raw_drift = _span(raw) if all(v is not None for v in raw) else None
        foot_drift = _span(contact) if len(contact) >= 2 else None
        baselines[action] = {
            "silhouette_y":raw,"silhouette_drift_px":raw_drift,
            "coordinate_space":"source" if boxes is not None else "cell",
            "silhouette_within_limit":None if raw_drift is None else raw_drift<=max_baseline_drift,
            "frames_with_foot_markers":len(contact),"lowest_marked_foot_drift_px":foot_drift,
            "marked_feet_within_limit":None if foot_drift is None else foot_drift<=max_baseline_drift,
        }
    return results, {"schema":"mossrail.studio-sprite-sheet-report/v1","size":[w,h],
                     "cell_size":[cw,ch] if boxes is None else None,
                     "layout":"grid" if boxes is None else "authored-boxes",
                     "inset":inset,"trim":trim,
                     "outer_trim_ltrb":[ox,oy,w%4-ox,h%4-oy] if boxes is None else None,
                     "max_baseline_drift_px":max_baseline_drift,"resampled":False,
                     "frames":frames,"baseline":baselines,"source_rgba_sha256":hashlib.sha256(image.tobytes()).hexdigest()}
