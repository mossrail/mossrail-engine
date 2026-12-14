"""Bounded sparse document streaming with resumable parallel work receipts."""
import argparse,collections,concurrent.futures,hashlib,json,os,re,resource,threading,time
from pathlib import Path
import numpy as np
from mossrail_creative_document import atomic,data,sha
from mossrail_creative_hybrid import integer
from mossrail_creative_rig3d import check

class LRU:
    def __init__(self,limit,loader):
        self.limit=limit;self.loader=loader;self.cache=collections.OrderedDict();self.lock=threading.Lock()
        self.current=self.peak=self.evictions=self.hits=0
    def get(self,key):
        with self.lock:
            if key in self.cache:
                self.hits+=1;self.cache.move_to_end(key);return self.cache[key]
            a=self.loader(key);check(len(a)<=self.limit,'tile exceeds cache quota')
            while self.current+len(a)>self.limit:
                self.current-=len(self.cache.popitem(last=False)[1]);self.evictions+=1
            self.cache[key]=a;self.current+=len(a);self.peak=max(self.peak,self.current);return a
def q(values,f):
    return float(np.quantile(values,f)) if values else None
def run(d,root,ck,cancel=None,stop_after=None,progress=None):
    start=time.perf_counter();shape=d['size'];W,H=shape;side=integer(d['tile_side'],8,128)
    integer(W,side,2**24);integer(H,side,2**24);n=side*side*4
    w=integer(d['jobs'],1,8);limit=integer(d['cache_bytes'],n,n*512)
    records=d['tiles'];check(1<=len(records)<=50000,'tile manifest quota')
    ordered=[];seen=set()
    for r in records:
        x,y=r['xy'];key=tuple(r['xy'])
        integer(x,0,(W-1)//side);integer(y,0,(H-1)//side)
        check(key not in seen and re.fullmatch('[a-f0-9]{64}',r['sha256']),'invalid tile entry')
        seen.add(key);ordered.append((key,r['sha256']))
    ordered.sort();manifest=sha(data({'size':shape,'side':side,'ordered':ordered,'op':d['op']}))
    check(d['op'] in ('invert','probe'),'unsupported batch operation')
    def loader(k):
        p=root/'tiles'/k;check(not p.is_symlink() and p.is_file() and p.stat().st_size==n,'missing/invalid tile blob')
        b=p.read_bytes();check(sha(b)==k,'tile content mismatch');return b
    cache=LRU(limit,loader);done=[];lat=[]
    if ck.exists():
        raw=json.loads(ck.read_text());check(raw['manifest']==manifest and raw['checksum']==sha(data(raw['done'])),'checkpoint integrity mismatch')
        done=raw['done'];check(len(done)<=len(ordered) and all(row['xy']==list(ordered[i][0]) and
             re.fullmatch('[a-f0-9]{64}',row['sha256']) for i,row in enumerate(done)),'checkpoint range mismatch')
    initial=len(done)
    def save():
        atomic(ck,data({'manifest':manifest,'done':done,'checksum':sha(data(done))}))
        if progress:progress(len(done),len(ordered))
    def tile(row):
        t=time.perf_counter();xy,k=row
        a=np.frombuffer(cache.get(k),np.uint8).reshape(side,side,4)
        if d['op']=='invert':
            b=a.copy();b[:,:,:3]=255-b[:,:,:3];digest=sha(b.tobytes())
        else:digest=k
        return {'xy':list(xy),'sha256':digest},(time.perf_counter()-t)*1000
    with concurrent.futures.ThreadPoolExecutor(max_workers=w) as pool:
        while len(done)<len(ordered) and not (cancel and cancel.exists()) and (stop_after is None or len(done)<stop_after):
            end=min(len(ordered),len(done)+w*4,stop_after or len(ordered))
            # bounded queue; only complete ordered prefixes may be published.
            for out,ms in pool.map(tile,ordered[len(done):end]):done.append(out);lat.append(ms)
            save()
    if not ck.exists():save()
    return {'complete':len(done)==len(ordered),'completed':len(done),'total':len(ordered),'resumed_from':initial,
      'result_sha256':sha(data(done)),'logical_rgba_bytes':W*H*4,'cache_peak_bytes':cache.peak,
      'working_set_declared_bound':limit+n*w*3,'cache_evictions':cache.evictions,'cache_hits':cache.hits,
      'wall_ms':(time.perf_counter()-start)*1000,'tile_latency_p50_ms':q(lat,.5),'tile_latency_p95_ms':q(lat,.95),
      'process_peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('checkpoint',type=Path)
    p.add_argument('--stop-after',type=int);p.add_argument('--cancel',type=Path);p.add_argument('--progress',action='store_true');a=p.parse_args()
    try:
        check(a.manifest.stat().st_size<=8*1024*1024,'invalid manifest size')
        pfn=(lambda done,total:print(json.dumps({'completed':done,'total':total}),file=__import__('sys').stderr,flush=True)) if a.progress else None
        print(json.dumps(run(json.loads(a.manifest.read_text()),a.manifest.resolve().parent,a.checkpoint,a.cancel,a.stop_after,pfn)))
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossPerf: '+str(e)+'\n')
