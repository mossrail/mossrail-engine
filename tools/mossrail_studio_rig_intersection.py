"""Bounded QA for sampled deformed triangles and pinned-view binary silhouettes."""

import hashlib
import math
import re

from PIL import Image

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


def _delta(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _cross(a,b):
    x,y,z=a; i,j,k=b
    return y*k-z*j,z*i-x*k,x*j-y*i


def _lerp(a,b,t):
    return tuple(x+t*(y-x) for x,y in zip(a,b))


def _normal(tri, e):
    a,b,c=tri
    v,w=_delta(b,a),_delta(c,a)
    n=_cross(v,w)
    length=math.hypot(*n)
    if length<=e*max(math.hypot(*v),math.hypot(*w),e):
        return None
    return tuple(x/length for x in n)


def _span(tri, distances, axis, origin, e):
    pts=[]
    for i in range(3):
        j=(i+1)%3
        u,v=distances[i],distances[j]
        if abs(u)<=e:
            pts.append(tri[i])
        if (u>e and v < -e) or (v>e and u < -e):
            pts.append(_lerp(tri[i],tri[j],u/(u-v)))
    return [min(line),max(line)] if (line:=[_dot(_delta(p,origin),axis) for p in pts]) else None


def _edge(a,b,p):
    return (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])


def _coplanar(a,b,normal,e):
    drop=max(range(3),key=lambda i: abs(normal[i]))
    origin=a[0]
    proj=lambda tri: [tuple(v for i,v in enumerate(_delta(p,origin)) if i!=drop) for p in tri]
    poly,clip=proj(a),proj(b)
    if _edge(*clip)<0:
        clip.reverse()
    span=max(math.dist(clip[i],clip[(i+1)%3]) for i in range(3))
    for l,r in zip(clip,clip[1:]+clip[:1]):
        if not poly:
            return None
        length=math.dist(l,r)
        if not length:
            continue
        out=[]
        for p,q in zip(poly[-1:]+poly[:-1],poly):
            u,v=_edge(l,r,p)/length,_edge(l,r,q)/length
            if (u>=-e)!=(v>=-e):
                out.append(_lerp(p,q,(u+e)/(u-v)))
            if v>=-e:
                out.append(q)
        poly=out
    if not poly:
        return None
    area2=abs(sum(x[0]*y[1]-x[1]*y[0] for x,y in zip(poly,poly[1:]+poly[:1])))
    span=max(span,*(math.dist(poly[i],poly[(i+1)%len(poly)]) for i in range(len(poly))))
    return "coplanar_overlap" if area2>e*span*8 else "contact"


def _classify(a,na,b,nb,e):
    da=[_dot(nb,_delta(p,b[0])) for p in a]
    db=[_dot(na,_delta(p,a[0])) for p in b]
    if min(da)>e or max(da)<-e or min(db)>e or max(db)<-e:
        return None
    axis=_cross(na,nb)
    length=math.hypot(*axis)
    if length<=1e-12:
        return _coplanar(a,b,na,e) if max(map(abs,da+db))<=e else None
    axis=tuple(x/length for x in axis)
    sa=_span(a,da,axis,a[0],e)
    sb=_span(b,db,axis,a[0],e)
    if sa is None or sb is None:
        return None
    overlap=min(sa[1],sb[1])-max(sa[0],sb[0])
    if overlap < -e:
        return None
    if overlap > e and min(da)<-e<e<max(da) and min(db)<-e<e<max(db):
        return "crossing"
    return "contact"


def intersections(vertices, triangles, pairs, *, epsilon=1e-8):
    """Test explicit selected face pairs, not whole first/last-pose volumes."""
    if (type(epsilon) not in (int,float) or not 1e-12<=epsilon<=1e-3 or
            not isinstance(vertices,list) or not 3<=len(vertices)<=65536 or
            not isinstance(triangles,list) or not 1<=len(triangles)<=32768 or
            not isinstance(pairs,list) or not 1<=len(pairs)<=32):
        raise ValueError("invalid rig geometry or tolerance")
    for v in vertices:
        if (not isinstance(v,(list,tuple)) or len(v)!=3 or
                any(type(x) not in (int,float) or not -1e7<=x<=1e7 for x in v)):
            raise ValueError("invalid rig vertex")
    faces=[]
    for f in triangles:
        if (not isinstance(f,(list,tuple)) or len(f)!=3 or
                any(type(i) is not int or not 0<=i<len(vertices) for i in f) or len(set(f))!=3):
            raise ValueError("invalid rig face")
        pts=tuple(vertices[i] for i in f)
        faces.append((pts,_normal(pts,epsilon),[(min(v),max(v)) for v in zip(*pts)]))

    def group(rows):
        if (not isinstance(rows,list) or not 1<=len(rows)<=4096 or
                any(type(i) is not int or not 0<=i<len(faces) for i in rows) or
                len(set(rows))!=len(rows)):
            raise ValueError("invalid part face selection")
        return sorted(rows)

    reports, seen, budget = [],set(),0
    for row in pairs:
        if (not isinstance(row,dict) or row.keys()!={"id","a","b"} or
                not isinstance(row["id"],str) or not _ID.fullmatch(row["id"]) or row["id"] in seen):
            raise ValueError("invalid or duplicate rig part-pair ID")
        seen.add(row["id"])
        a,b=group(row["a"]),group(row["b"])
        if set(a)&set(b):
            raise ValueError("part face groups must be disjoint")
        budget+=len(a)*len(b)
        if budget>500000:
            raise ValueError("rig intersection pair budget exceeded")
        totals={"crossing":0,"coplanar_overlap":0,"contact":0}
        hits={k:[] for k in totals}
        near=0
        degenerate=[i for i in (*a,*b) if faces[i][1] is None]
        skip=set(degenerate)
        for i in a:
            if i in skip:
                continue
            p,np,bp=faces[i]
            for j in b:
                if j in skip:
                    continue
                q,nq,bq=faces[j]
                if any(s[1]+epsilon < t[0] or t[1]+epsilon < s[0] for s,t in zip(bp,bq)):
                    continue
                near+=1
                kind=_classify(p,np,q,nq,epsilon)
                if kind:
                    totals[kind]+=1
                    if len(hits[kind])<32:
                        hits[kind].append([i,j])
        reports.append({"id":row["id"],"candidate_pairs":len(a)*len(b),"overlapping_aabbs":near,
                        "counts":totals,"face_witnesses":hits,"degenerate_faces":len(degenerate),
                        "degenerate_witness":sorted(degenerate)[:32],
                        "ok":not (totals["crossing"] or totals["coplanar_overlap"] or degenerate)})
    return {"schema":"mossrail.studio-rig-intersection/v1","epsilon":epsilon,
            "ok":all(r["ok"] for r in reports),"pairs":reports,
            "scope":"triangle surface intersections at supplied pose, not volumetric containment"}


def compare_silhouettes(near, far):
    """Compare same-camera masks. Equality of the camera itself is caller-pinned."""
    if (not isinstance(near,Image.Image) or not isinstance(far,Image.Image) or
            near.mode not in ("1","L") or far.mode not in ("1","L") or near.size!=far.size or
            not 1<=near.width*near.height<=4_194_304):
        raise ValueError("silhouettes require same bounded 1/L mask dimensions")
    a,b=near.convert("L"),far.convert("L")
    u,v=a.tobytes(),b.tobytes()
    if set(u+v)-{0,255}:
        raise ValueError("silhouettes must be binary 0/255")
    union=0
    inter=0
    for x,y in zip(u,v):
        union+=bool(x or y)
        inter+=bool(x and y)
    return {"schema":"mossrail.studio-rig-silhouette/v1","size":list(a.size),
            "near_bbox_xyxy":a.getbbox(),"far_bbox_xyxy":b.getbbox(),
            "near_pixels":u.count(255),"far_pixels":v.count(255),
            "intersection":inter,"union":union,
            "iou_ppm":inter*1_000_000//union if union else None,
            "near_sha256":hashlib.sha256(u).hexdigest(),"far_sha256":hashlib.sha256(v).hexdigest(),
            "camera_verified":False}
