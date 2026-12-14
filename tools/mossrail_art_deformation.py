"""Art 180: detect annotated anatomical distortions and raster discontinuities."""
import argparse,io,json,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw
from scipy.ndimage import label
from mossrail_art_anatomy import verify
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import name,canonical

def evaluate(im,profile,d):
    r=verify(profile,d)
    h,w=im.shape[:2]; mask=im[:,:,3]>=128
    def point(v):
        need(len(v)==2 and all(type(n) is int and 0<=n<s for n,s in zip(v,[w,h])),'annotation outside pixels')
        return tuple(v)
    lookup={q['id']:point(q['at']) for q in reversed(d['observations'])}
    bones={b['id']:b for b in profile['bones']}
    def bone(k):
        b=bones[k]
        return [lookup.get(b[x]) for x in ['a','b']]
    flags=[]
    for z in r['findings']:
        k=z['id'];loc=[lookup[k]] if k in lookup else [x for x in bone(k) if x is not None] if k in bones else []
        if not loc:
            for a in profile.get('angles',[]):
                if a['id']==k and a['joint'] in lookup:loc=[lookup[a['joint']]]
        flags.append(dict(kind=z['kind'],id=k,at=loc,detail=z))
    for k in r['uncertain_landmarks']:
        if k in lookup:flags.append(dict(kind='ambiguous-landmark',id=k,at=[lookup[k]]))
    # Within a user-annotated test box, the named contour endpoints must
    # belong to one silhouette component (8-connectivity permits diagonals).
    for q in d['continuity']:
        x,y,ww,hh=q['box'];need(all(type(n) is int for n in q['box']) and 0<=x<x+ww<=w and 0<=y<y+hh<=h,'continuity box')
        a,b=[point(q[k]) for k in ('a','b')];need(all(x<=u<x+ww and y<=v<y+hh for u,v in (a,b)),'continuity witness outside box')
        group,_=label(mask[y:y+hh,x:x+ww],structure=np.ones((3,3),int));u,v=[int(group[yy-y,xx-x]) for xx,yy in (a,b)]
        if not u or u!=v:flags.append(dict(kind='contour-disconnected',id=name(q['id']),at=[a,b]))
    def cross(a,b):return a[0]*b[1]-a[1]*b[0]
    for q in d['disallowed_crossings']:
        a,b=bone(q['first']);c,e=bone(q['second']);k=name(q['id'])
        if None in (a,b,c,e):flags.append(dict(kind='intersection-unobserved',id=k,at=[]));continue
        a,b,c,e=[np.asarray(v,int) for v in (a,b,c,e)]
        ab=b-a;cd=e-c;den=cross(ab,cd)
        if den:
            t=cross(c-a,cd)/den;u=cross(c-a,ab)/den
            if 0<t<1 and 0<u<1:flags.append(dict(kind='intersection',id=k,at=[list(map(int,np.rint(a+t*ab)))]))
        elif cross(c-a,ab)==0 and any(ab):
            z=int(np.argmax(abs(ab)));lo=max(min(a[z],b[z]),min(c[z],e[z]));hi=min(max(a[z],b[z]),max(c[z],e[z]))
            if hi>lo:
                t=((float(lo)+float(hi))/2-a[z])/ab[z];flags.append(dict(kind='intersection',id=k,at=[list(map(int,np.rint(a+t*ab)))]))
    seen=set();exceptions={}
    for q in d.get('exceptions',[]):
        key=(q['kind'],name(q['id']));need(key not in exceptions,'duplicate exception')
        need(name(q['reviewer'])!=name(d['author']) and len(q['reason'].strip())>=10 and q['revision']==d['reference']['sha256'],'exception requires independent review and pinned reason')
        exceptions[key]=q
    overlay=Image.fromarray(im.copy());suspect=Image.new('L',(w,h));dr=ImageDraw.Draw(overlay);ms=ImageDraw.Draw(suspect)
    for q in flags:
        key=(q['kind'],q['id']);q['review']=exceptions.get(key);seen.add(key)
        for x,y in q['at']:
            dr.rectangle((x-1,y-1,x+1,y+1),outline=(255,181,50,255) if q['review'] else (255,55,116,255))
            if not q['review']:ms.rectangle((x-1,y-1,x+1,y+1),fill=255)
    need(set(exceptions)<=seen,'stale exception no longer matches a finding')
    return {'operation':'art.180','findings':flags,'unresolved':sum(not z['review'] for z in flags),
      'scope':'annotated anatomy, projected intersections, 8-connected silhouette within declared regions'},overlay,suspect

def run(job,out):
    d=json.loads(job.read_text());p=d['profile'];need(sha(canonical(p))==d['profile_revision'],'stale profile')
    im=image(job.resolve().parent,d['reference']);r,preview,mask=evaluate(im,p,d)
    r.update(asset=name(d['asset']),revision=d['reference']['sha256'])
    blobs={'report.json':json.dumps(r,indent=2,allow_nan=False).encode()}
    for k,v in [('preview.png',preview),('suspect.png',mask)]:
        b=io.BytesIO();v.save(b,format='PNG');blobs[k]=b.getvalue()
    rawzip(out,blobs);return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:print(json.dumps({'unresolved':run(a.job,a.out)['unresolved']}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Deformation: '+str(e)+'\n')
