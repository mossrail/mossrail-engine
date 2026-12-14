"""Read-only audit of authored token pairs and browser layout/semantics receipts."""

import re
import unicodedata

_ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}")
_HEX=re.compile(r"#[0-9a-fA-F]{6}")


def _id(v):
    if not isinstance(v,str) or not _ID.fullmatch(v):
        raise ValueError("invalid UI audit identifier")
    return v


def _number(v,lo,hi):
    if type(v) not in (float,int) or not lo<=v<=hi:
        raise ValueError("invalid UI numeric value")
    return float(v)


def _array(v,lo,hi):
    if not isinstance(v,(list,tuple)) or not lo<=len(v)<=hi:
        raise ValueError("UI array outside bounds")
    return v


def _hex(value):
    if not isinstance(value,str) or not _HEX.fullmatch(value):
        raise ValueError("UI color must be opaque #RRGGBB")
    return value.upper()


def _luma(value):
    channels=bytes.fromhex(_hex(value)[1:])
    values=[n/255 for n in channels]
    return sum(k*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4)
               for k,x in zip((.2126,.7152,.0722),values))


def contrast(fg,bg):
    """Relative luminance contrast ratio for two single opaque sRGB colors."""
    a,b=sorted((_luma(fg),_luma(bg)))
    return (b+.05)/(a+.05)


def _caption(name):
    if not isinstance(name,str) or len(name)>240 or any(ord(c)<32 and c not in "\t\n\r" for c in name):
        raise ValueError("invalid accessible name")
    return " ".join(unicodedata.normalize("NFC",name).split())


def _row(value,baseline):
    required={"id","role","name","rect"}|({"tolerance_px"} if baseline else set())
    if (not isinstance(value,dict) or not required<=value.keys() or
            value.keys()-required-{"focusable"}):
        raise ValueError("invalid UI mapping row")
    row={"id":_id(value["id"]),"role":_id(value["role"]),"name":_caption(value["name"])}
    x,y,w,h=_array(value["rect"],4,4)
    row["rect"]=[_number(x,-1e5,1e5),_number(y,-1e5,1e5),
                 _number(w,0,1e5),_number(h,0,1e5)]
    if baseline:
        row["tolerance_px"]=_number(value["tolerance_px"],0,2048)
    if "focusable" in value:
        if type(value["focusable"]) is not bool:
            raise ValueError("focusable observation must be boolean")
        row["focusable"]=value["focusable"]
    return row


def _map(rows,baseline):
    by_id={}
    for v in _array(rows,1 if baseline else 0,256):
        row=_row(v,baseline)
        if row["id"] in by_id:
            raise ValueError("duplicate UI mapping ID")
        by_id[row["id"]]=row
    return by_id


def _edges(rect):
    x,y,w,h=rect
    return x,y,x+w,y+h


def _area(a,b):
    return max(0.,min(a[2],b[2])-max(a[0],b[0]))*max(0.,min(a[3],b[3])-max(a[1],b[1]))


def compare_layout(expected,observed,*,viewport):
    """Compare explicit mock annotations to browser-emitted rectangles in CSS px."""
    vw,vh=_array(viewport,2,2)
    view=(0.,0.,_number(vw,1,16384),_number(vh,1,16384))
    want,seen=_map(expected,True),_map(observed,False)
    rows=[]
    for key,item in want.items():
        if key not in seen:
            rows.append({"id":key,"issues":["missing"],"expected":item,"observed":None,"ok":False})
            continue
        obs=seen[key]
        a,b=_edges(item["rect"]),_edges(obs["rect"])
        d=[x-y for x,y in zip(b,a)]
        maximum=max(map(abs,d))
        overlap=_area(a,b)
        area_observed=_area(b,b)
        union=_area(a,a)+area_observed-overlap
        issues=[]
        if item["role"]!=obs["role"]:
            issues.append("role")
        if item["name"]!=obs["name"]:
            issues.append("accessible_name")
        if "focusable" in item and item["focusable"]!=obs.get("focusable"):
            issues.append("focusable")
        if maximum>item["tolerance_px"]:
            issues.append("layout_tolerance")
        if area_observed==0:
            issues.append("empty_observed_bounds")
        if _area(a,view)==_area(a,a) and area_observed>0 and _area(b,view)<area_observed:
            issues.append("observed_outside_viewport")
        rows.append({"id":key,"issues":issues,"expected":item,"observed":obs,"ok":not issues,
                     "edge_delta_observed_minus_expected_px":d,"max_abs_edge_delta_px":maximum,
                     "bounds_iou_ppm":int(overlap*1_000_000/union) if union else None,
                     "observed_viewport_coverage_ppm":int(_area(b,view)*1_000_000/area_observed)
                                                     if area_observed else None})
    return {"schema":"mossrail.studio-ui-layout-audit/v1","viewport_css_px":list(view[2:]),
            "ok":all(r["ok"] for r in rows),"rows":rows,
            "extra_observed_ids":sorted(seen.keys()-want.keys()),
            "scope":"authored mock geometry vs observed bounds and semantic fields, not image similarity"}


def review(tokens,pairs,expected,observed,*,viewport):
    if not isinstance(tokens,dict) or not 2<=len(tokens)<=128:
        raise ValueError("invalid audit style tokens")
    tokens={_id(k):_hex(v) for k,v in tokens.items()}
    checks=[]
    seen=set()
    for r in _array(pairs,1,128):
        if not isinstance(r,dict) or r.keys()!={"id","foreground","background","min_ratio"}:
            raise ValueError("invalid UI contrast pair")
        key,fg,bg=(_id(r[k]) for k in ("id","foreground","background"))
        if key in seen or fg not in tokens or bg not in tokens:
            raise ValueError("duplicate pair or missing style token")
        seen.add(key)
        minimum=_number(r["min_ratio"],1,21)
        ratio=contrast(tokens[fg],tokens[bg])
        checks.append({"id":key,"foreground":fg,"background":bg,"foreground_rgb":tokens[fg],
                       "background_rgb":tokens[bg],"ratio":round(ratio,6),
                       "min_ratio":minimum,"ok":ratio>=minimum})
    layout=compare_layout(expected,observed,viewport=viewport)
    return {"schema":"mossrail.studio-ui-audit/v1","ok":layout["ok"] and all(x["ok"] for x in checks),
            "contrast_pairs":checks,"layout":layout,
            "scope":"declared opaque token contrast and observed CSS/AX fields only; no compliance claim"}
