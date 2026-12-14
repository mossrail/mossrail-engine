"""Bounded region residency with deterministic LOD and actual payload loads."""
from copy import deepcopy
from mossrail_document import Fault

def need(ok,msg):
    if not ok:
        raise Fault('MR_REGION_STREAM',msg)
def ref(key):
    x,z,lod=key
    return {'region':[x,z],'id':f'{x}:{z}','lod':lod}
def stream(camera_path,region_cells,radius,budget,load,*,invalidates=None,before=None):
    cache={};frames=[]
    stats={k:0 for k in ('loads','evictions','reuses','misses','max_active','invalidations')}
    static=invalidates if invalidates is not None else {}
    for i,(x,z) in enumerate(camera_path):
        dirty={tuple(p) for p in static.get(i,())}
        if before is not None:
            dirty.update(tuple(p) for p in before(i))
        cx,cz=x//region_cells,z//region_cells
        candidates=sorted((max(abs(rx-cx),abs(rz-cz)),rx,rz)
                          for rx in range(cx-radius,cx+radius+1) for rz in range(cz-radius,cz+radius+1))
        desired=[(rx,rz,1 if d==0 else 2 if d==1 else 4) for d,rx,rz in candidates[:budget]]
        wanted=set(desired)
        loaded=[];unloaded=[];reused=[];missing=[];active=[]
        for key in sorted(cache):
            stale=key[:2] in dirty
            if stale or key not in wanted:
                del cache[key]
                unloaded.append({**ref(key),'reason':'invalidated' if stale else 'not_selected'})
                stats['invalidations']+=int(stale)
        for key in desired:
            entry=ref(key)
            if key in cache:
                reused.append(entry)
            else:
                payload=load(*key)
                if payload is None:
                    missing.append(entry)
                    continue
                cache[key]=deepcopy(payload)
                loaded.append(entry)
            active.append({**entry,'payload':cache[key]})
        for label,items in (('loads',loaded),('evictions',unloaded),('reuses',reused),('misses',missing)):
            stats[label]+=len(items)
        stats['max_active']=max(stats['max_active'],len(active))
        need(len(cache)<=budget,'Region residency exceeded its cap.')
        frames.append({'frame':i,'camera':[x,z],'center':[cx,cz],'loaded':loaded,'unloaded':unloaded,
                       'reused':reused,'missing':missing,'active':active})
    return {'frames':frames,'stats':stats}
