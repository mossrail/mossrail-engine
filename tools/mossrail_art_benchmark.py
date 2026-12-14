"""Art 193: paired art-processing benchmark with blind review and uncertainty."""
import argparse,hashlib,io,json,os,platform,random,time,zipfile
from pathlib import Path
import numpy as np
from PIL import Image
from mossrail_art_efficiency import generate,VERSION
from mossrail_art_grid import need,png,rawzip,sha
from mossrail_art_identity import image
from mossrail_art_palette_registry import canonical,name

def interval(rows,seed):
    if not rows:return None
    n=len(rows);v=np.asarray(rows,float);rng=np.random.default_rng(seed)
    samples=np.mean(v[rng.integers(0,n,size=(1500,n))],axis=1)
    return {'estimate':float(v.mean()),'lo':float(np.quantile(samples,.025)),'hi':float(np.quantile(samples,.975)),'n':n,
       'method':'paired task bootstrap, 1500 resamples; conditional on fixture set'}

def run(root,d,lock,blindout):
    tasks=d['tasks'];need(3<=len(tasks)<=16 and len({q['id'] for q in tasks})==len(tasks),'need distinct bounded fixed tasks')
    grant=d['grants'];need(sha(canonical(grant))==d['grants_sha256'],'stale grants')
    for q in tasks:
        r=grant.get(q['id'],{});need(r.get('sha256')==q['source']['sha256'] and r.get('scope')=='private-benchmark' and r.get('origin'),'benchmark reference lacks approval for this exact use')
    seed=d['seed'];need(type(seed) is int and 0<=seed<2**32,'invalid seed')
    pr=random.Random(seed);results=[];files={};mappings={};blind_tasks=[]
    budget=d['budget_ms'];need(type(budget) is int and 10<=budget<=1000,'budget bounds')
    for q in tasks:
        k=name(q['id']);im=image(root,q['source']);h,w=im.shape[:2]
        x,y,a,b=q['region'];need(all(type(n) is int for n in q['region']) and 0<=x<x+a<=w and 0<=y<y+b<=h and h*w<=500000,'task geometry')
        colors=q['palette'];need(2<=len(colors)<=16 and all(len(c)==3 and all(type(v) is int and 0<=v<=255 for v in c) for c in colors),'palette bounds')
        schedule=['dense','regional'];pr.shuffle(schedule);arms={};anon=['sample-one','sample-two'];pr.shuffle(anon);mappings[k]=dict(zip(anon,schedule))
        paths={}
        native=im[y:y+b,x:x+a];files[f'{k}/reference.png']=png(native)
        blind_tasks.append({'id':k,'reference':f'{k}/reference.png','tracks':anon,'criteria':['native raster clarity','consistency with task palette and reference'],'scope':'restricted regional preview, no performance or variant labels'})
        for arm,v in zip(schedule,anon):
            start=time.perf_counter_ns();cpu=time.process_time_ns();failed=None;imout=None
            try:imout,loss,n=generate(im,{'region':q['region'],'palette':colors},arm=='dense')
            except (ValueError,MemoryError) as e:failed=type(e).__name__
            ms=(time.perf_counter_ns()-start)/1e6;cpu_ms=(time.process_time_ns()-cpu)/1e6
            if ms>budget:failed='budget-overrun'
            r=dict(wall_ms=ms,cpu_ms=cpu_ms,failure=failed,hardware_gpu=None,rework_requests=None)
            if imout is not None:
                bitmap=png(imout[y:y+b,x:x+a]);paths[v]=sha(bitmap);files[f'{k}/{v}.png']=bitmap
                r.update(oklab_error=loss,samples=n,rgba_sha256=sha(imout.tobytes()))
            arms[arm]=r
        results.append({'task':k,'input_revision':q['source']['sha256'],'versions':{'dense':'dense-oklab/1','regional':VERSION},
           'budget_ms':budget,'arms':arms,'blind_crop_hashes':paths,
           'pixel_equal':arms['dense'].get('rgba_sha256') is not None and arms['dense'].get('rgba_sha256')==arms['regional'].get('rgba_sha256')})
    files['review-instructions.json']=canonical({'tasks':blind_tasks,'score_range':[1,5],'rework':'true if meaningful visible changes are needed','reports_must_include_crop_sha256':True})
    rawzip(blindout,files);diff=[v['arms']['dense']['wall_ms']-v['arms']['regional']['wall_ms'] for v in results if all(not x['failure'] for x in v['arms'].values())]
    m={'operation':'art.193','suite':name(d['suite']),'seed':seed,'methodology':{'budget_ms_per_arm':budget,'attempts_per_arm':1,'notes':'same process and input per pair; arm order randomized; bootstrap conditional; over-budget captured after call returns'},
       'runtime':{'machine':platform.machine(),'logical_cpus':os.cpu_count(),'python':platform.python_version(),'kernel':platform.release()},
       'blind_zip_sha256':sha(blindout.read_bytes()),'fixtures':d,'tasks':results,'wall_ms_saved':interval(diff,seed),'token_or_energy_measured':False}
    with lock.open('xb') as f:f.write(canonical({'measurement':m,'mapping':mappings}))
    return m
def finish(lock,review,out):
    obj=json.loads(lock.read_text());m=obj['measurement'];mapping=obj['mapping']
    need(review['blind_zip_sha256']==m['blind_zip_sha256'] and review.get('blinded') is True,'review must pin blind pack')
    name(review['reviewer']);rs=review['scores'];by={r['task']:r for r in rs};tasks=m['tasks']
    need(len(rs)==len(by)==len(tasks) and set(by)==set(mapping),'incomplete review')
    def score(q):
        need(type(q['quality']) is int and 1<=q['quality']<=5 and type(q['rework']) is bool and len(q['notes'].strip())>=8,'invalid review score')
        return q['quality']
    for v in tasks:
        k=v['task'];row=by[k];t=row['tracks'];need(set(t)==set(mapping[k]),'bad review track')
        for label,arm in mapping[k].items():
            q=t[label];need(q['sha256']==v['blind_crop_hashes'][label],'review uses wrong raster')
            v['arms'][arm]['review_quality']=score(q);v['arms'][arm]['rework_requests']=int(q['rework'])
            v['arms'][arm]['review_note']=q['notes']
    m['blind_review']={'reviewer':review['reviewer'],'human':review.get('human',False),'scope':'reported blinded reviewer with crop hash, not proof of subjective equivalence'}
    m['quality_delta_points']=interval([v['arms']['regional']['review_quality']-v['arms']['dense']['review_quality'] for v in tasks],m['seed'])
    m['rework_delta']=interval([v['arms']['regional']['rework_requests']-v['arms']['dense']['rework_requests'] for v in tasks],m['seed'])
    rawzip(out,{'report.json':canonical(m),'blind-review.json':canonical(review)});return m

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='verb',required=True)
    x=sub.add_parser('run');x.add_argument('root',type=Path);x.add_argument('fixtures',type=Path);x.add_argument('lock',type=Path);x.add_argument('blind',type=Path)
    x=sub.add_parser('finish');x.add_argument('lock',type=Path);x.add_argument('review',type=Path);x.add_argument('out',type=Path)
    a=p.parse_args()
    try:
        if a.verb=='run':run(a.root.resolve(),json.loads(a.fixtures.read_text()),a.lock,a.blind)
        else:finish(a.lock,json.loads(a.review.read_text()),a.out)
    except (ValueError,TypeError,KeyError,OSError) as e:p.exit(2,'Art Benchmark: '+str(e)+'\n')
