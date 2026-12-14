"""§177: pivot/landmark alignment and flicker or motion discontinuities."""
import argparse,io,json
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_identity import aligned,image
from mossrail_art_silhouette import luminance
from mossrail_art_grid import need,rawzip
from mossrail_art_palette_registry import name

def evaluate(frames,metadata,d):
    W,H=d['size'];anchor=d['anchor']
    need(type(W) is int and type(H) is int and 16<=W<=256 and 16<=H<=256 and 3<=len(frames)<=120,'temporal budget')
    need(len(anchor)==2 and all(type(a) is int and 0<=a<=n for a,n in zip(anchor,[W,H])),'invalid pivot target')
    P=[aligned(im,q['pivot'],W,H,anchor) for im,q in zip(frames,metadata)]
    dt=[q['ms'] for q in metadata];need(all(type(x) is int and 1<=x<=10000 for x in dt),'invalid frame timing')
    shifts=[]
    for q in metadata:
        shift=[]
        for k,initial in metadata[0].get('landmarks',{}).items():
            if k not in q.get('landmarks',{}):continue
            offset=np.asarray(q['landmarks'][k])-q['pivot']-(np.asarray(initial)-metadata[0]['pivot'])
            need(offset.shape==(2,) and np.all(np.isfinite(offset)) and np.max(np.abs(offset))<=2*max(W,H),'invalid landmark witness')
            shift.append(offset)
        shifts.append(np.median(shift,axis=0).tolist() if shift else None)
    descriptions=[];viol=[]
    need(len(d['regions']) in range(1,17),'region quota')
    for r in d['regions']:
        k=name(r['id']);x,y,w,h=r['box']
        need(all(type(v) is int for v in r['box']) and 0<=x<x+w<=W and 0<=y<y+h<=H,'invalid review rectangle')
        limit=r.get('flicker_threshold',.12);jump=r.get('max_landmark_jump_px',4)
        need(0<=limit<=1 and 0<=jump<=512,'invalid continuity thresholds')
        crops=[a[y:y+h,x:x+w] for a in P]
        means=[]
        for im in crops:
            mask=im[:,:,3]>=128;means.append(float(luminance(im[:,:,:3])[mask].mean()) if mask.any() else None)
        suppress=set(r.get('intentional',[]))
        need(all(type(i) is int and 0<=i<len(P) and metadata[i].get('kind') in ('smear','effect') for i in suppress),'intentional frames require smear or effect tags')
        transitions=[]
        for i in range(1,len(P)):
            A,B=crops[i-1:i+1]; masks=(A[:,:,3]>=128)&(B[:,:,3]>=128)
            contrast=float(np.abs(luminance(A[:,:,:3])-luminance(B[:,:,:3]))[masks].mean()) if masks.any() else None
            motion=float(np.linalg.norm(np.asarray(shifts[i])-shifts[i-1])) if shifts[i] is not None and shifts[i-1] is not None else None
            transitions.append({'frame':i,'changed_pixels':int(np.any(A!=B,axis=2).sum()),
                 'luma_difference_native':contrast,'landmark_flow_px':motion,'landmark_flow_px_per_s':motion*1000/dt[i-1] if motion is not None else None})
            if not {i-1,i}&suppress and motion is not None and motion>jump:
                viol.append({'region':k,'frame':i,'kind':'landmark-jump','px':motion})
        for i in range(1,len(P)-1):
            a,b,c=means[i-1:i+2]
            if not {i-1,i,i+1}&suppress and None not in (a,b,c) and abs(a-c)<limit*.35 and min(abs(a-b),abs(c-b))>=limit:
                viol.append({'region':k,'frame':i,'kind':'luma-flicker','delta':b-(a+c)*.5})
        descriptions.append({'id':k,'transitions':transitions,'ignored_effect_frames':sorted(suppress)})
    return P,{'operation':'art.177','frames':len(P),'pinned_pivots_aligned':True,'landmark_motion_proxy':True,'violations':viol,'regions':descriptions}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        d=json.loads(a.job.read_text());j=d['frames'];need(3<=len(j)<=120,'frame quota');root=a.job.resolve().parent
        ims=[image(root,q) for q in j]
        P,r=evaluate(ims,j,d);r.update(asset=name(d['asset']),source_revisions=[q['sha256'] for q in j])
        sample=P[:8];w,h=d['size'];sheet=Image.new('RGBA',(w*len(sample),h))
        for i,v in enumerate(sample):sheet.paste(Image.fromarray(v),(i*w,0))
        b=io.BytesIO();sheet.save(b,format='PNG');rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':b.getvalue()})
        print(json.dumps({'frames':len(P),'violations':len(r['violations'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Temporal: '+str(e)+'\n')
