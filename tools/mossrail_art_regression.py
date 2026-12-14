"""Art 189: versioned golden rasters, exact regional diffs and gated promotion."""
import argparse,copy,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_identity import image
from mossrail_art_palette_registry import canonical,name
from mossrail_art_peer_review import replay

def inspect(root,baseline,d):
    need(baseline['schema']=='mossrail.art-goldens/v1' and sha(canonical(baseline))==d['expect_baseline'],'stale baseline')
    k=name(d['asset']);g=baseline['goldens'][k];prev=image(root,g['image']);nxt=image(root,d['candidate'])
    need(prev.shape==nxt.shape,'golden dimensions differ')
    h,w=prev.shape[:2]
    delta=np.max(np.abs(nxt.astype(np.int16)-prev.astype(np.int16)),axis=2)
    cover=np.zeros((h,w),bool);metrics=[]
    for q in g['regions']:
        key=name(q['id']);x,y,a,b=q['box'];limit=q['max_changed'];tol=q['tolerance']
        need(all(type(x) is int for x in q['box']) and 0<=x<x+a<=w and 0<=y<y+b<=h and type(limit) is int and 0<=limit<=a*b and type(tol) is int and 0<=tol<=255,'invalid golden tolerance or bounds')
        need(not cover[y:y+b,x:x+a].any(),'overlapping scope regions')
        cover[y:y+b,x:x+a]=True
        z=delta[y:y+b,x:x+a]
        n=int((z>tol).sum());permit=max(0,n-limit)
        metrics.append(dict(id=key,box=q['box'],measured_changed=n,max_changed=limit,tolerance=tol,excess=permit,reason=q.get('reason')))
        need((limit==tol==0) or (type(q.get('reason')) is str and len(q['reason'].strip())>=10),'nonzero tolerance needs recorded rationale')
    outside=np.where((delta>0)&~cover)
    n=len(outside[0]);allowed=np.zeros((h,w),bool);bad=~cover&(delta>0)
    for q in metrics:
        x,y,a,b=q['box'];higher=delta[y:y+b,x:x+a]>q['tolerance']
        if q['excess']:bad[y:y+b,x:x+a]=higher
        else:allowed[y:y+b,x:x+a]=delta[y:y+b,x:x+a]>0
    heat=np.zeros((h,w,4),np.uint8);heat[bad]=(255,55,105,255);heat[allowed]=(255,190,60,255)
    r={'operation':'art.189','asset':k,'baseline_version':baseline['version'],'baseline_revision':d['expect_baseline'],
       'golden_sha256':g['image']['sha256'],'candidate_sha256':d['candidate']['sha256'],'outside_scope':n,
       'outside_bbox':None if not n else [int(outside[1].min()),int(outside[0].min()),int(outside[1].max())+1,int(outside[0].max())+1],
       'all_changed':int((delta>0).sum()),'regions':metrics,'passed':not n and not any(q['excess'] for q in metrics)}
    return r,heat
def run(verb,root,baseline,d,out):
    r,heat=inspect(root,baseline,d);files={}
    if verb=='promote':
        p=d['policy'];need(sha(canonical(p))==baseline['review_policy_sha256'],'review policy differs from trusted baseline')
        approval=replay(root,p,d['approval'])
        need(approval['status']=='approved' and approval['asset']==r['asset'] and approval['revision']==r['candidate_sha256'],'exact candidate requires independent approval')
        need(not r['outside_scope'],'promotion would absorb changes outside approved regions; update scoped policy separately')
        need(r['all_changed']>0,'no golden update necessary')
        baseline=copy.deepcopy(baseline);baseline['previous']=d['expect_baseline'];baseline['version']+=1
        baseline['goldens'][r['asset']]['image']=d['candidate']
        r.update(promoted=True,approval_head=approval['head'],new_baseline_sha256=sha(canonical(baseline)))
        files['goldens.json']=canonical(baseline)
    b=io.BytesIO();Image.fromarray(heat).save(b,format='PNG')
    rawzip(out,{**files,'report.json':canonical(r),'diff.png':b.getvalue()});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['check','promote']);p.add_argument('root',type=Path);p.add_argument('baseline',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        r=run(a.verb,a.root.resolve(),json.loads(a.baseline.read_text()),json.loads(a.job.read_text()),a.out)
        if a.verb=='check' and not r['passed']:p.exit(1,'Art Regression: visual regression\n')
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Regression: '+str(e)+'\n')
