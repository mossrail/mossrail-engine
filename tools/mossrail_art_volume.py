"""Art 178: inspect projected area and annotated body segments per pose."""
import argparse, io, json, math
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need, rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import name

def evaluate(frames, job):
    meta=job['frames']; need(2<=len(frames)==len(meta)<=64,'frame quota')
    seg=job['segments']; need(1<=len(seg)<=24,'segment quota')
    ids=[name(s['id']) for s in seg];need(len(set(ids))==len(ids),'duplicate segment')
    profiles=job['poses'];need(1<=len(profiles)<=32 and 'neutral' in profiles,'pose limits')
    rows=[]; violations=[]
    def point(q,k,w,h):
        p=q['landmarks'][k];need(len(p)==2 and all(type(c) in (int,float) and math.isfinite(c) and 0<=c<t for c,t in zip(p,[w,h])),'invalid landmark')
        return p
    for i,(im,q) in enumerate(zip(frames,meta)):
        h,w=im.shape[:2]; ppu=q.get('ppu',1)
        need(type(ppu) in (int,float) and .125<=ppu<=1024,'invalid pixels per unit')
        areas=float(im[:,:,3].sum())/(255*ppu**2);need(areas>0,'empty sprite')
        lengths={k:math.dist(point(q,s['a'],w,h),point(q,s['b'],w,h))/ppu for k,s in zip(ids,seg)}
        need(all(v>0 for v in lengths.values()),'zero length segment')
        rows.append({'frame':i,'pose':name(q['pose']),'area_world2':areas,'segment_lengths':lengths})
    b=job.get('baseline',0);need(type(b) is int and 0<=b<len(rows) and rows[b]['pose']=='neutral','invalid baseline')
    ref=rows[b]
    for row in rows:
        p=profiles[row['pose']];need(row['pose']=='neutral' or bool(str(p.get('reason','')).strip()),'stylization requires rationale')
        vals={'area':row['area_world2']/ref['area_world2'],**{k:x/ref['segment_lengths'][k] for k,x in row['segment_lengths'].items()}}
        row.update(ratios=vals,rationale=p.get('reason'))
        limits=p['limits'];need(set(limits)==set(vals),'every metric needs explicit limits')
        for k,v in vals.items():
            lo,hi=limits[k];need(0<lo<=hi<=8,'invalid pose limits')
            if not lo<=v<=hi:violations.append({'frame':row['frame'],'pose':row['pose'],'metric':k,'ratio':v,'limit':[lo,hi]})
    return {'operation':'art.178','baseline':b,'rows':rows,'violations':violations,'metric_scope':'alpha-weighted projected area, not 3D volume'}

def run(jobfile,out):
    job=json.loads(jobfile.read_text());meta=job['frames']
    need(2<=len(meta)<=64,'frame quota')
    frames=[];n=0
    for q in meta:
        im=image(jobfile.resolve().parent,q);n+=im.shape[0]*im.shape[1]
        need(n<=4_000_000,'decoded batch exceeds budget');frames.append(im)
    r=evaluate(frames,job);r.update(asset=name(job['asset']),revisions=[q['sha256'] for q in meta])
    sample=frames[:8];height=max(x.shape[0] for x in sample)
    sheet=Image.new('RGBA',(sum(x.shape[1] for x in sample),height)); x=0
    for im in sample:sheet.paste(Image.fromarray(im),(x,0));x+=im.shape[1]
    buf=io.BytesIO();sheet.save(buf,format='PNG')
    rawzip(out,{'report.json':json.dumps(r,allow_nan=False,indent=2).encode(),'preview.png':buf.getvalue()})
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:r=run(a.job,a.out);print(json.dumps({'violations':len(r['violations'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Volume: '+str(e)+'\n')
