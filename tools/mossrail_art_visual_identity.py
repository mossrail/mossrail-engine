"""Art 190: compare repeat-use risk and vocabulary coherence, not originality."""
import argparse,itertools,json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from mossrail_art_grid import need,rawzip,sha
from mossrail_art_identity import image
from mossrail_art_palette_registry import name,canonical
from mossrail_art_reference_learning import features

def signature(im):
    yy,xx=np.where(im[:,:,3]>=128);need(len(yy)>=8,'empty signature witness')
    p=im[yy.min():yy.max()+1,xx.min():xx.max()+1]
    # Normalized diagnostic representation only; pixels in the source never change.
    scaled=np.asarray(Image.fromarray(p).resize((32,32),Image.Resampling.NEAREST))
    solid=scaled[:,:,3]>=128
    edge=solid & ~binary_erosion(solid)
    return solid,edge,scaled[:,:,:3],features(im)

def overlap(a,b):
    return int((a&b).sum())/max(1,int((a|b).sum()))
def compare(a,b,weights):
    A,E,ac,_=a;B,F,bc,_=b;common=A&B
    similarity=[overlap(A,B),overlap(E,F),1-float(np.abs(ac.astype(int)-bc.astype(int))[common].mean()/255) if common.any() else 0]
    return float(np.dot(weights,similarity)),dict(zip(['silhouette_iou','outline_iou','overlap_color_agreement'],similarity))

def run(root,d,out):
    v=d['vocabulary'];need(d['vocabulary_sha256']==sha(canonical(v)),'stale visual vocabulary')
    need(1<=len(v['roles'])<=16,'vocabulary roles')
    w=v['weights'];need(len(w)==3 and all(0<=q<=1 for q in w) and abs(sum(w)-1)<1e-9,'identity weights')
    threshold=v['review_similarity'];floor=v['min_role_diversity']
    need(0<threshold<=1 and 0<=floor<=1,'invalid identity thresholds')
    assets=d['assets'];refs=d.get('reference_assets',[]);need(2<=len(assets)<=32 and len(refs)<=32,'identity batch quota')
    if refs:
        reg=d['rights'];need(sha(canonical(reg))==d['rights_sha256'],'reference rights not pinned')
        for q in refs:
            p=reg.get(q['id'],{});need(p.get('revision')==q['sha256'] and p.get('scope')=='internal-similarity-review' and p.get('grant'),'reference not authorized for similarity review')
    allids=[name(q['id']) for q in assets+refs];need(len(set(allids))==len(allids),'duplicate identity')
    info={q['id']:signature(image(root,q)) for q in assets+refs};pairs=[];matches=[];drifts=[]
    for a,b in itertools.chain(itertools.combinations(assets,2),itertools.product(assets,refs)):
        score,parts=compare(info[a['id']],info[b['id']],w)
        rec={'a':a['id'],'b':b['id'],'kind':'external' if b in refs else 'internal','score':score,'metrics':parts,
             'exact_file_match':a['sha256']==b['sha256'],'review':score>=threshold or a['sha256']==b['sha256']}
        pairs.append(rec)
        if rec['review']:matches.append(rec)
    diversity={}
    for role,r in v['roles'].items():
        name(role);need(bool(r['features']) and isinstance(r['description'],str) and len(r['description'])>=5,'role vocabulary must have description and bands')
        ids={q['id'] for q in assets if q['role']==role}
        if len(ids)>=2:
            dists=[1-p['score'] for p in pairs if {p['a'],p['b']}<=ids]
            diversity[role]={'pairs':len(dists),'mean_distance':float(np.mean(dists)),'below_target':float(np.mean(dists))<floor}
        for k in sorted(ids):
            profile=info[k][3]
            for key,[low,high] in r['features'].items():
                need(key in profile and 0<=low<=high<=128,'invalid vocabulary band')
                if not low<=profile[key]<=high:drifts.append(dict(asset=k,role=role,metric=key,observed=profile[key],band=[low,high]))
    need(all(q['role'] in v['roles'] for q in assets),'role missing from vocabulary')
    r={'operation':'art.190','vocabulary_id':name(v['id']),'vocabulary_sha256':d['vocabulary_sha256'],'pairs':pairs,'review_signals':matches,'vocabulary_drift':drifts,'diversity':diversity,
       'limitation':'Similarity is a bounded review signal, not copyright, originality or a legal determination.'}
    rawzip(out,{'report.json':canonical(r)});return r
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:run(a.root.resolve(),json.loads(a.job.read_text()),a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Visual Identity: '+str(e)+'\n')
