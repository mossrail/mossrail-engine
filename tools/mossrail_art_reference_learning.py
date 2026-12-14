"""Art 187: infer coarse rules only from locally authorized references."""
import argparse,json,math
from pathlib import Path
import numpy as np
from scipy.ndimage import label
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import canonical,name
from mossrail_art_silhouette import luminance

FEATURES=('palette_density','mid_luminance','mean_chroma','foreground_coverage','largest_cluster_share','height_width_ratio','quadrant_balance')
def features(im,roi=None):
    h,w=im.shape[:2];x,y,a,b=roi or [0,0,w,h]
    need(all(type(n) is int for n in [x,y,a,b]) and 0<=x<x+a<=w and 0<=y<y+b<=h,'invalid ROI')
    im=im[y:y+b,x:x+a];fg=im[:,:,3]>=128;ys,xs=np.where(fg);num=len(xs);need(num>=8,'too little foreground')
    rgb=im[:,:,:3][fg];colors=len(np.unique(rgb,axis=0))
    groups,n=label(fg);counts=np.bincount(groups[fg])
    q=[((xs<a/2)==left)&((ys<b/2)==top) for top in (True,False) for left in (True,False)]
    return dict(zip(FEATURES,[colors/num,float(np.median(luminance(rgb))),float(np.mean(np.max(rgb,axis=1)-np.min(rgb,axis=1))/255),
      num/(a*b),counts.max()/num,(int(ys.max())-int(ys.min())+1)/(int(xs.max())-int(xs.min())+1),max(float(v.mean()) for v in q)]))

def fit(root,registry,d):
    need(sha(canonical(registry))==d['policy_sha256'],'rights registry changed')
    p=registry['references'];role=name(d['role']);purpose=name(d['purpose']);need(purpose in registry['allowed_purposes'],'purpose not allowed')
    refs=d['references'];need(2<=len(refs)<=24 and len({v['id'] for v in refs})==len(refs),'distinct reference quota')
    # Check every reference before reading any image bytes.
    for q in refs:
        k=name(q['id']);need(k in p,'reference authorization missing')
        e=p[k];need(e['status']=='authorized' and purpose in e['uses'] and e['role']==role and e['sha256']==q['sha256'],'reference is not authorized for this purpose and revision')
        need(all(type(e[z]) is str and 4<=len(e[z].strip())<=1024 for z in ('origin','grant','license')),'authorization record incomplete')
    vals=[];provenance=[]
    for q in refs:
        e=p[q['id']];im=image(root,q);vals.append(features(im,q.get('roi')))
        provenance.append({'id':q['id'],**{k:e[k] for k in ('origin','grant','license','sha256')}})
    need(len({q['sha256'] for q in refs})==len(refs),'reuse of identical references')
    bands={}
    for k in FEATURES:
        z=[v[k] for v in vals];unit=.25 if k=='height_width_ratio' else .1
        lo=max(0,math.floor((min(z)-unit/2)/unit)*unit);hi=math.ceil((max(z)+unit/2)/unit)*unit
        bands[k]=[round(lo,3),round(hi,3)]
    return {'operation':'art.187','role':role,'purpose':purpose,'coarse_bands':bands,'provenance':provenance,'policy_sha256':d['policy_sha256'],'exports_reference_pixels':False}

def assess(root,model,q):
    need(q['sha256'] not in {x['sha256'] for x in model['provenance']},'a reference is not a transfer candidate')
    need(set(model['coarse_bands'])==set(FEATURES) and q['role']==model['role'],'rule model role mismatch')
    f=features(image(root,q),q.get('roi'));errors=[]
    for k,v in f.items():
        lo,hi=model['coarse_bands'][k]
        if not lo<=v<=hi:errors.append({'feature':k,'observed':v,'band':[lo,hi]})
    return {'candidate_sha256':q['sha256'],'observed':f,'differences':errors,'scope':'coarse independent measurements, not copying or legal clearance'}

def run(root,registry,d,out):
    m=fit(root,registry,d);r={'model':m,'candidates':[assess(root,m,q) for q in d.get('candidates',[])]}
    rawzip(out,{'report.json':canonical(r)});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('rights',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:run(a.root.resolve(),json.loads(a.rights.read_text()),json.loads(a.job.read_text()),a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Reference Learning: '+str(e)+'\n')
