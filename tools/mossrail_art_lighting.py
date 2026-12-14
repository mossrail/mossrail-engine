"""§167: directional lighting checks using authored normals and regions."""
import argparse,io,json,math
from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np
from mossrail_art_clusters import read
from mossrail_art_grid import need,sha,rawzip
from mossrail_art_material_consistency import box

def unit(a):
    p=np.asarray(a,float);need(p.shape==(3,) and np.all(np.isfinite(p)),'invalid direction')
    n=np.linalg.norm(p);need(n>1e-10,'zero direction');return p/n
def fraction(q,a,b):return type(q) in (int,float) and math.isfinite(q) and a<=q<=b
def witness(im,r):
    patch=box(im,r['box']);rgb=patch[patch[:,:,3]==255,:3].astype(float)/255
    l=np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)
    y=l@[.2126,.7152,.0722]
    return {'median_luminance':float(np.median(y)), 'median_linear_rgb':np.median(l,axis=0).tolist(),'solid_samples':len(rgb)}
def inspect(im,d):
    prof=d['light'];direction=unit(prof['direction']);kelvin=prof['reference_kelvin']
    lo,hi=prof['luminance_range'];need(fraction(kelvin,1000,30000) and fraction(lo,0,1) and fraction(hi,lo,1),'invalid light calibration')
    threshold=prof.get('minimum_lit_delta',.08);shadow_tol=prof.get('minimum_shadow_delta',threshold)
    need(fraction(threshold,0,1) and fraction(shadow_tol,0,1),'invalid luminance deltas')
    samples={};skipped=[]
    for r in d['regions']:
        k=r['id'];kind=r.get('kind','surface')
        need(isinstance(k,str) and k and k not in samples and kind in ('surface','occluded','emissive','exception','white_reference'),'invalid light witness')
        if kind=='exception':need(isinstance(r['reason'],str) and len(r['reason'])>=5,'exception requires justification')
        m=witness(im,r);m.update(id=k,kind=kind,box=r['box'])
        if kind in ('emissive','exception'):
            m['reason']=r.get('reason','declared emissive surface')
            skipped.append(k)
        elif kind=='surface':
            m['expected_cosine']=float(np.dot(unit(r['normal']),direction))
        elif kind=='white_reference':
            lr,lg,lb=m['median_linear_rgb'];m['warm_cool_bias']=(lr-lb)/max(1e-8,lr+lg+lb)
        samples[k]=m
    pairs=[];viol=[]
    for index,r in enumerate(d['pairs']):
        A=samples[r['lit']];B=samples[r['shade']]
        need(A['id']!=B['id'],'lighting pair is the same region')
        if A['id'] in skipped or B['id'] in skipped:
            pairs.append({'pair':index,'status':'exempt'});continue
        need(A['kind']=='surface' and B['kind'] in ('surface','occluded'),'invalid comparison roles')
        need(A['expected_cosine']>.05 and (B['kind']=='occluded' or B['expected_cosine']<A['expected_cosine']-.05),'inconsistent authored lighting labels')
        v=A['median_luminance']-B['median_luminance'];margin=shadow_tol if B['kind']=='occluded' else threshold
        outcome='inverted' if v< -margin else 'flat' if v<margin else 'ok'
        if outcome!='ok':viol.append({'kind':outcome,'pair':index})
        if not lo<=A['median_luminance']<=hi:viol.append({'kind':'intensity','region':A['id']})
        pairs.append({'pair':index,'lit':A['id'],'shade':B['id'],'delta_luminance':v,'status':outcome})
    if 'white_reference_bias' in prof:
        ref=prof['white_reference_bias'];tol=prof.get('white_bias_tolerance',.1)
        need(fraction(ref,-1,1) and fraction(tol,0,1),'invalid temperature witness')
        for k,r in samples.items():
            if 'warm_cool_bias' in r and abs(r['warm_cool_bias']-ref)>tol:viol.append({'kind':'warm_cool_bias','region':k})
    return {'operation':'art.167','status':'review' if viol else 'consistent',
      'declared_direction':direction.tolist(),'declared_kelvin':kelvin,'samples':list(samples.values()),
      'comparisons':pairs,'violations':viol,'exempt':skipped,
      'scope':'screen analysis with author-supplied world normals and reference temperature, not photometric estimation from surface color'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('image',type=Path);p.add_argument('job',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    try:
        j=json.loads(a.job.read_text());raw,im=read(a.image);need(sha(raw)==j['expect'] and isinstance(j['asset'],str) and 0<len(j['asset'])<=64,'invalid source revision')
        need(2<=len(j['regions'])<=64 and 1<=len(j['pairs'])<=128,'lighting analysis quota')
        r=inspect(im,j);r.update(asset=j['asset'],revision=sha(raw))
        scene=Image.fromarray(im);draw=ImageDraw.Draw(scene)
        for t in r['samples']:
            x,y,w,h=t['box'];col=(238,190,89,255) if t['kind']=='surface' else (65,207,181,255)
            draw.rectangle((x,y,x+w-1,y+h-1),outline=col)
        b=io.BytesIO();scene.save(b,format='PNG')
        rawzip(a.out,{'report.json':json.dumps(r,indent=2).encode(),'preview.png':b.getvalue()})
        print(json.dumps({'status':r['status'],'violations':len(r['violations'])}))
    except (TypeError,ValueError,KeyError,OSError) as e:p.exit(2,'Art Lighting: '+str(e)+'\n')
if __name__=='__main__':main()
