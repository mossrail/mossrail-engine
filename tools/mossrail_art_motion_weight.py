"""Art 179: measure projected mass trajectory, foot plants and action timing."""
import argparse, io, json, math
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_grid import need,rawzip
from mossrail_art_identity import image
from mossrail_art_palette_registry import name

def evaluate(frames,d):
    j=d['frames'];need(4<=len(j)==len(frames)<=96,'frame count')
    rows=[]; errors=[]; ms=0
    def xy(p):
        need(len(p)==2 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e6 for x in p),'invalid point')
        return np.asarray(p,dtype=float)
    def issue(k,i,**extra):errors.append(dict(kind=k,frame=i,**extra))
    sliding=d.get('max_sliding_px',1);ground=d.get('max_ground_error_px',1)
    need(0<=sliding<=20 and 0<=ground<=20,'invalid thresholds')
    starts={}; plants={}; prev_v=None
    for i,(im,q) in enumerate(zip(frames,j)):
        dt=q['ms'];need(type(dt) is int and 1<=dt<=10000,'invalid frame duration')
        pivot=xy(q['pivot']); origin=xy(q['world']); a=im[:,:,3].astype(float); total=a.sum();need(total>0,'empty frame')
        y,x=np.indices(a.shape)
        c=origin-pivot+np.array([(a*x).sum()/total,(a*y).sum()/total])
        feet={};meta=q['feet'];need(set(meta)=={'left','right'},'two named foot witnesses required')
        for k,foot in meta.items():
            p=xy(foot['px']);h,w=a.shape;need(0<=p[0]<w and 0<=p[1]<h,'foot outside native frame')
            z=origin-pivot+p;status=foot['state'];need(status in ('plant','swing'),'invalid foot state')
            feet[k]={'world':z.tolist(),'state':status}
            if status=='plant':
                if k not in starts: starts[k]=z
                delta=float(np.linalg.norm(z-starts[k]))
                if delta>sliding:issue('foot-slide',i,foot=k,px=delta)
                if 'ground_y' in q and abs(z[1]-q['ground_y'])>ground:issue('off-ground',i,foot=k,px=abs(z[1]-q['ground_y']))
                plants.setdefault(k,[]).append(i)
            else:starts.pop(k,None)
        vel=(c-np.array(rows[-1]['mass_world']))*1000/(ms-rows[-1]['ms']) if rows else None
        acc=(vel-prev_v)*2000/(ms-rows[-2]['ms']) if prev_v is not None else None
        rows.append(dict(frame=i,ms=ms,mass_world=c.tolist(),velocity_px_s=vel.tolist() if vel is not None else None,acceleration_px_s2=acc.tolist() if acc is not None else None,feet=feet,phase=q.get('phase')))
        prev_v=vel;ms+=dt
    mode=d['mode'];need(mode in ('walk','attack'),'unknown mode')
    timing={}
    if mode=='walk':
        strikes=[k for i,r in enumerate(rows) for k,v in r['feet'].items() if v['state']=='plant' and (not i or rows[i-1]['feet'][k]['state']=='swing')]
        if len(set(strikes))!=2 or any(x==y for x,y in zip(strikes,strikes[1:])):issue('walk-cadence',0,strikes=strikes)
        timing['strikes']=strikes
        lap=xy(d['cycle_displacement']);delta=np.array(rows[-1]['mass_world'])-rows[0]['mass_world']
        if np.linalg.norm(lap-delta)>d.get('cycle_tolerance_px',1):issue('walk-cycle-seam',len(rows)-1,mass_delta=delta.tolist())
        if {k:v['state'] for k,v in rows[0]['feet'].items()}!={k:v['state'] for k,v in rows[-1]['feet'].items()}:issue('walk-contact-seam',len(rows)-1)
    else:
        phases=[r['phase'] for r in rows]; sequence=['ready','anticipation','impact','recovery','ready']
        compressed=[v for i,v in enumerate(phases) if not i or v!=phases[i-1]]
        if compressed!=sequence: issue('attack-phase-order',0,actual=compressed)
        else:
            axis=xy(d['axis']);need(np.linalg.norm(axis)>0,'attack axis missing');axis/=np.linalg.norm(axis)
            v=[float(np.dot(axis,r['mass_world'])) for r in rows];i,j,k=[phases.index(s) for s in sequence[1:4]]
            timing=dict(anticipation_ms=rows[j]['ms']-rows[i]['ms'],impact_ms=rows[k]['ms']-rows[j]['ms'],recovery_ms=rows[-1]['ms']-rows[k]['ms'])
            for key,val in timing.items():
                lo,hi=d['timing_limits'][key];need(0<=lo<=hi<=1e6,'bad timing limits')
                if not lo<=val<=hi:issue('attack-timing',j,phase=key,value=val)
            if v[0]-min(v[i:j])<d.get('min_anticipation_px',1):issue('weak-anticipation',i)
            if max(v[j:k])-min(v[i:j])<d.get('min_impact_px',2):issue('weak-impact',j)
            if abs(v[-1]-v[0])>d.get('recovery_tolerance_px',1):issue('unrecovered',len(rows)-1)
    return {'operation':'art.179','mode':mode,'timing':timing,'frames':rows,'issues':errors,'mass_model':'projected alpha centroid, excluding effects by selecting isolated actor layer'}

def run(p,out):
    d=json.loads(p.read_text());need(4<=len(d['frames'])<=96,'frame quota');j=d['frames']
    ims=[];budget=0
    for q in j:
        im=image(p.resolve().parent,q);budget+=im.shape[0]*im.shape[1];need(budget<=4_000_000,'batch pixel quota');ims.append(im)
    r=evaluate(ims,d);r.update(asset=name(d['asset']),revisions=[q['sha256'] for q in j])
    ims=ims[:8];canvas=Image.new('RGBA',(sum(x.shape[1] for x in ims),max(x.shape[0] for x in ims)));x=0
    for im in ims:canvas.paste(Image.fromarray(im),(x,0));x+=im.shape[1]
    b=io.BytesIO();canvas.save(b,format='PNG')
    rawzip(out,{'report.json':json.dumps(r,indent=2,allow_nan=False).encode(),'preview.png':b.getvalue()});return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:r=run(a.job,a.out);print(json.dumps({'issues':len(r['issues'])}))
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Motion Weight: '+str(e)+'\n')
