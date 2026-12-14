"""Art 185: reviewed multilayer masks with atomic output and exact rollback."""
import argparse,json
from pathlib import Path
import numpy as np
from mossrail_art_grid import need,sha,png,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import canonical,name

def mask(im):
    v=im[:,:,0];need(np.all(im[:,:,1]==v) and np.all(im[:,:,2]==v) and np.all(im[:,:,3]==255) and np.all((v==0)|(v==255)),'use opaque binary greyscale mask')
    return v==255

def build(root,job):
    layers=job['layers'];need(1<=len(layers)<=16,'layer quota');ids=set();records=[]
    for q in layers:
        k=name(q['id']);need(k not in ids,'duplicate layer');ids.add(k)
        old=image(root,q['source']);h,w=old.shape[:2]
        new=image(root,q['candidate']);allowed=mask(image(root,q['mask']));protected=mask(image(root,q['approved']))
        need(old.shape==new.shape and allowed.shape==protected.shape==(h,w),'layer geometry mismatch')
        x,y,a,b=q['region'];need(all(type(n) is int for n in q['region']) and 0<=x<x+a<=w and 0<=y<y+b<=h,'region outside layer')
        permitted=np.zeros((h,w),bool);permitted[y:y+b,x:x+a]=True;permitted &= allowed & ~protected
        candidate_diff=np.any(old!=new,axis=2);ys,xs=np.where(permitted&candidate_diff)
        need(len(xs)<=32_000,'regional operation quota')
        result=old.copy();result[ys,xs]=new[ys,xs]
        ops=[{'xy':[int(x),int(y)],'from':old[y,x].tolist(),'to':new[y,x].tolist()} for y,x in zip(ys,xs)]
        records.append(dict(id=k,size=[w,h],region=q['region'],source=q['source'],mask=q['mask'],approved=q['approved'],
         before_rgba=sha(old.tobytes()),after_rgba=sha(result.tobytes()),edits=ops,ignored_outside=int((candidate_diff&~permitted).sum()),
         protected_pixel_changes_rejected=int((candidate_diff&allowed&protected).sum())))
    return {'operation':'art.185','asset':name(job['asset']),'layers':records}

def execute(root,sources,p,reverse=False):
    need(p['operation']=='art.185','wrong patch schema')
    files={};seen=set()
    for q in p['layers']:
        k=name(q['id']);need(k not in seen and k in sources,'missing or repeated routed layer');seen.add(k)
        route=sources[k];src=image(root,route);h,w=src.shape[:2]
        allowed=mask(image(root,q['mask']));protected=mask(image(root,q['approved']))
        a,b=('to','from') if reverse else ('from','to')
        need(q['size']==[w,h] and allowed.shape==protected.shape==(h,w),'stale layer geometry')
        need(sha(src.tobytes())==q['after_rgba' if reverse else 'before_rgba'],'stale layer pixels')
        if not reverse:need(route['sha256']==q['source']['sha256'],'stale layer file bytes')
        x0,y0,ww,hh=q['region'];need(all(type(n) is int for n in q['region']) and 0<=x0<x0+ww<=w and 0<=y0<y0+hh<=h,'invalid reviewed box')
        dst=src.copy();points=set();need(len(q['edits'])<=32_000,'regional operation quota')
        for e in q['edits']:
            x,y=e['xy'];need(type(x) is int and type(y) is int and x0<=x<x0+ww and y0<=y<y0+hh and (x,y) not in points,'duplicate or out-of-scope patch')
            need(allowed[y,x] and not protected[y,x] and src[y,x].tolist()==e[a],'patch attempts to touch protected pixels or stale colors')
            need(all(type(v) is int and 0<=v<=255 for v in e[b]) and len(e[b])==4,'invalid patch RGBA')
            dst[y,x]=e[b];points.add((x,y))
        need(sha(dst.tobytes())==q['before_rgba' if reverse else 'after_rgba'],'destination differs from reviewed RGBA')
        if reverse:
            original=image(root,q['source']);need(np.array_equal(dst,original),'original pin does not match inverse')
            raw=(root/q['source']['path']).read_bytes();need(sha(raw)==q['source']['sha256'],'original file changed')
            files[f'layers/{k}.png']=raw
        else:files[f'layers/{k}.png']=png(dst)
    need(seen==set(sources),'unexpected routed layer')
    return files

def main(verb,root,jobfile,out):
    d=json.loads(jobfile.read_text())
    if verb=='preview':
        p=build(root,d);files=execute(root,{x['id']:x['source'] for x in p['layers']},p)
    else:
        p=d['patch'];need(sha(canonical(p))==d['approved_patch_sha256'],'reviewed patch digest mismatch')
        files=execute(root,d['routes'],p,verb=='undo')
    rawzip(out,{**files,'patch.json':canonical(p),'report.json':canonical({'status':verb,'patch_sha256':sha(canonical(p)),'layer_count':len(p['layers']),'edits':sum(len(x['edits']) for x in p['layers'])})});return p
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('verb',choices=['preview','apply','undo']);p.add_argument('root',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:main(a.verb,a.root.resolve(),a.job,a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Region Patch: '+str(e)+'\n')
