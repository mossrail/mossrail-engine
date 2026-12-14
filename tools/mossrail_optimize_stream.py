"""Compare uncached pinned delivery against bounded LRU and concurrent prefetch."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import re
from pathlib import Path
from mossrail_document import Workspace, address, encode, fail

MAX_FILE=8*1024*1024
MAX_READ=256*1024*1024

def need(ok, code, message):
    if not ok:fail('MR_OPTIMIZE_STREAM_'+code,message)

def run(root,spec):
    if not isinstance(root,Workspace):
        p=Path(root)
        with Workspace(p,p/'build/engine',read_only=True) as w:
            return run(w,spec)
    need(type(spec) is dict and spec.keys()=={'assets','sequence','budget_bytes','prefetch'},'SCHEMA','Expected exact stream plan.')
    assets,seq,budget,look=(spec[k] for k in ('assets','sequence','budget_bytes','prefetch'))
    need(type(assets) is list and 1<=len(assets)<=128 and type(seq) is list and 1<=len(seq)<=512
         and type(budget) is int and 1<=budget<=32*1024**2 and type(look) is int and 0<=look<=4,
         'LIMIT','Stream plan exceeds its size or cache limits.')
    pins={}
    for row in assets:
        need(type(row) is dict and row.keys()=={'id','path','sha256'} and type(row['id']) is str
             and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',row['id']) and row['id'] not in pins
             and type(row['sha256']) is str and re.fullmatch(r'[0-9a-f]{64}',row['sha256']),
             'SCHEMA','Expected unique pinned asset references.')
        address(row['path'])
        pins[row['id']]=(row['path'],row['sha256'])
    need(all(type(k) is str and k in pins for k in seq),'SCHEMA','Unknown delivery asset.')
    def read(k):
        path,expected=pins[k]
        try:
            raw,_=root.read(path,MAX_FILE)
        except OSError:
            fail('MR_OPTIMIZE_STREAM_PATH','Cannot securely open the requested stream resource.')
        got=sha256(raw).hexdigest()
        need(got==expected,'PIN','Requested resource does not match its pin.')
        return raw,got
    before=[]; baseline={'reads':0,'bytes_read':0}
    for key in seq:
        raw,digest=read(key)
        baseline['reads']+=1
        baseline['bytes_read']+=len(raw)
        need(baseline['bytes_read']<=MAX_READ,'LIMIT','Uncached sequence exceeds read budget.')
        before.append([key,digest,len(raw)])
    del raw
    stats=dict(reads=0,bytes_read=0,hits=0,evictions=0,prefetch_jobs=0,prefetch_used=0,peak_cache_bytes=0,peak_pending=0)
    cache=OrderedDict(); pending={};resident=0;after=[]
    with ThreadPoolExecutor(max_workers=max(1,look),thread_name_prefix='mossrail-prefetch') as pool:
        for i,key in enumerate(seq):
            for k in seq[i+1:i+1+look]:
                if k!=key and k not in cache and k not in pending and len(pending)<look:
                    pending[k]=pool.submit(read,k)
                    stats['prefetch_jobs']+=1
            stats['peak_pending']=max(stats['peak_pending'],len(pending))
            if key in cache:
                stats['hits']+=1
                cache.move_to_end(key)
                raw,digest=cache[key]
            else:
                job=pending.pop(key,None)
                raw,digest=job.result() if job else read(key)
                stats['prefetch_used']+=int(job is not None)
                stats['reads']+=1
                stats['bytes_read']+=len(raw)
                if len(raw)<=budget:
                    while resident+len(raw)>budget:
                        _,(old,_)=cache.popitem(last=False)
                        resident-=len(old)
                        stats['evictions']+=1
                    cache[key]=(raw,digest)
                    resident+=len(raw)
                    stats['peak_cache_bytes']=max(stats['peak_cache_bytes'],resident)
            after.append([key,digest,len(raw)])
    need(before==after and not pending,'COMPARE','Optimized pinned delivery differs from the baseline.')
    return {'schema':'mossrail.optimize-stream/v1','equivalent':True,'trace_sha256':sha256(encode(after)).hexdigest(),
            'deliveries':len(after),'baseline':baseline,'optimized':stats,'budget_bytes':budget,'prefetch':look,
            'max_prefetch_bytes':look*MAX_FILE,'saved_bytes':baseline['bytes_read']-stats['bytes_read']}
