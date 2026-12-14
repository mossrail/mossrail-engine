"""Offline particle graph: actual numeric states, collisions and preview channels."""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys

from mossrail_document import Fault, decode, encode, fail
from mossrail_vfx_emit import spawn,acceleration

ID=re.compile(r'[A-Za-z][A-Za-z0-9_.-]{0,47}\Z')
FIELDS={'id','preset','trigger','shape','count','life','velocity','spread','accel','wind','turbulence',
        'radius','bounce_ppm','frames','trail','light','density','scale_curve'}
PRESETS={'fire','smoke','water','dust','magic','impact','weather'}
BOUND=20_000

def need(ok,msg,code='MR_VFX_GRAPH'):
    if not ok:
        fail(code,msg)

def integer(x,lo,hi):
    return type(x) is int and lo<=x<=hi

def name(x):
    return type(x) is str and ID.fullmatch(x) is not None

def vec(x,limit):
    return type(x) is list and len(x)==3 and all(integer(v,-limit,limit) for v in x)

def validate(doc):
    need(type(doc) is dict and doc.keys()=={'schema','ticks','seed','particle_budget','camera','lod_distance','boxes','emitters'}
         and doc['schema']=='mossrail.vfx-graph/v1' and integer(doc['ticks'],1,240) and integer(doc['seed'],0,2**32-1)
         and integer(doc['particle_budget'],1,128) and vec(doc['camera'],BOUND) and integer(doc['lod_distance'],1,BOUND)
         and type(doc['boxes']) is list and len(doc['boxes'])<=32 and type(doc['emitters']) is list
         and 1<=len(doc['emitters'])<=16,'Expected exact versioned and bounded VFX graph.')
    boxids=set()
    for b in doc['boxes']:
        need(type(b) is dict and b.keys()=={'id','lo','hi'} and name(b['id']) and b['id'] not in boxids
             and vec(b['lo'],BOUND) and vec(b['hi'],BOUND) and all(a<c for a,c in zip(b['lo'],b['hi'])),
             'Invalid collision box.')
        boxids.add(b['id'])
    emitters={}
    for e in doc['emitters']:
        need(type(e) is dict and e.keys()==FIELDS and name(e['id']) and e['id'] not in emitters and
             type(e['preset']) is str and e['preset'] in PRESETS and
             integer(e['count'],1,32) and integer(e['life'],1,120) and all(vec(e[k],128) for k in ('velocity','accel','wind'))
             and integer(e['spread'],0,128) and integer(e['turbulence'],0,64) and integer(e['radius'],0,40)
             and integer(e['bounce_ppm'],0,1_000_000) and integer(e['frames'],1,32) and integer(e['trail'],0,16)
             and integer(e['light'],0,255) and integer(e['density'],0,255),'Invalid VFX emitter parameters.')
        s=e['shape'];tr=e['trigger'];c=e['scale_curve']
        need(type(s) is dict and s.keys()=={'kind','lo','hi'} and s['kind'] in ('point','box','surface') and
             vec(s['lo'],BOUND) and vec(s['hi'],BOUND) and all(a<=b for a,b in zip(s['lo'],s['hi']))
             and (s['kind']!='point' or s['lo']==s['hi']),'Invalid particle shape.')
        need(type(c) is list and 2<=len(c)<=16 and all(type(k) is list and len(k)==2 and integer(k[0],0,1_000_000)
             and integer(k[1],0,4096) for k in c) and c[0][0]==0 and c[-1][0]==1_000_000
             and all(a[0]<b[0] for a,b in zip(c,c[1:])),'Expected complete increasing scale curve.')
        need(type(tr) is dict and type(tr.get('kind')) is str,'Missing emitter trigger.')
        kind=tr['kind']
        ok=(kind=='burst' and tr.keys()=={'kind','tick'} and integer(tr['tick'],0,doc['ticks']-1)
            or kind=='continuous' and tr.keys()=={'kind','period'} and integer(tr['period'],1,240)
            or kind=='event' and tr.keys()=={'kind','event'} and name(tr['event'])
            or kind=='sub' and tr.keys()=={'kind','parent','on'} and name(tr['parent']) and
            tr['on'] in ('collision','death'))
        need(ok,'Invalid emitter trigger.')
        emitters[e['id']]=e
    done=set()
    def visit(key,route):
        need(key in emitters and key not in route,'Sub-emitter parent missing or cyclic.')
        if key in done:
            return
        t=emitters[key]['trigger']
        if t['kind']=='sub':
            visit(t['parent'],route|{key})
        done.add(key)
    for key in emitters:
        visit(key,set())
    return dict(sorted(emitters.items()))

def triggers(track,ticks):
    if track is None:
        return {}
    need(type(track) is dict and track.get('version')==1 and integer(track.get('frame_count'),1,3600)
         and type(track.get('frames')) is list and len(track['frames'])==track['frame_count'],
         'Expected complete event track.','MR_VFX_TRACK')
    rows={}
    for i,r in enumerate(track['frames']):
        need(type(r) is dict and type(r.get('frame')) is int and r['frame']==i and
             type(r.get('events')) is list and len(r['events'])<=256,'Unordered event track.','MR_VFX_TRACK')
        if i<ticks:
            rows[i]=Counter(e['type'] for e in r['events'] if type(e) is dict and name(e.get('type')))
    return rows

def hw_step(rows):
    script=Path(__file__).with_name('mossrail_vfx_compute.py')
    env={'PATH':os.defpath,'EGL_PLATFORM':'surfaceless','LIBGL_ALWAYS_SOFTWARE':'1',
         'LP_NUM_THREADS':'2','MESA_SHADER_CACHE_DISABLE':'true','LANG':'C.UTF-8'}
    try:
        r=subprocess.run(['/usr/bin/prlimit','--as=2147483648','--cpu=8','--',sys.executable,str(script)],
                         input=encode(rows),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=env,
                         timeout=12,check=False)
    except (OSError,subprocess.TimeoutExpired):
        fail('MR_VFX_GPU','Software compute unavailable or over deadline.')
    need(r.returncode==0 and len(r.stdout)<65536,'Numeric VFX compute worker failed.','MR_VFX_GPU')
    v=decode(r.stdout)
    if v.get('ok') is False:
        fail('MR_VFX_GPU','Numeric VFX compute rejected the dispatch.')
    return v.get('result',v)

def run(workspace,graph,track=None,gpu=False):
    from mossrail_vfx_collision import advance
    from mossrail_vfx_preview import decorate
    raw,_=workspace.read(graph,128*1024)
    doc=decode(raw)
    emitters=validate(doc)
    times=doc['ticks'];seed=doc['seed'];budget=doc['particle_budget']
    live=[];output=[];serial=0;totals=Counter();samples=[];expected=[];children={}
    by_tick=triggers(decode(workspace.read(track,16*1024*1024)[0]) if track else None,times)
    for key,e in emitters.items():
        t=e['trigger']
        if t['kind']=='sub':
            children.setdefault((t['parent'],t['on']),[]).append(key)
    for tick in range(times):
        pending=[];still=[];collisions=[]
        for p in live:
            e=emitters[p['emitter']]
            p['age']+=1
            if p['age']>=p['life']:
                pending.extend((c,p['pos'],1) for c in children.get((e['id'],'death'),()))
                continue
            change=list(acceleration(seed,e,p,tick))
            velocity=[v+d for v,d in zip(p['velocity'],change)]
            point,out,found=advance(p['pos'],velocity,e['radius'],doc['boxes'],e['bounce_ppm'])
            if gpu and len(samples)<128 and not found:
                samples.append({'pos':p['pos'][:],'velocity':p['velocity'][:],'accel':change})
                expected.append({'pos':list(point),'velocity':list(out)})
            p['pos'],p['velocity']=list(point),list(out)
            contacts=[c for c in found if c['kind']=='impact']
            if contacts:
                pending.extend((c,p['pos'],1) for c in children.get((e['id'],'collision'),()))
            collisions.extend({'particle':p['id'],'emitter':e['id'],**c} for c in found)
            p['trail']=(p['trail']+[p['pos'][:]])[-max(1,e['trail']):]
            still.append(p)
        for key,e in emitters.items():
            t=e['trigger'];k=t['kind']
            count=int(k=='continuous' and tick%t['period']==0 or k=='burst' and tick==t['tick'])
            if k=='event':
                count=by_tick.get(tick,{}).get(t['event'],0)
            if count:
                pending.append((key,None,count))
        live=still;count=0;dropped=0;culled=0
        for key,origin,multiplicity in pending:
            e=emitters[key];n=e['count']*multiplicity
            center=origin if origin is not None else e['shape']['lo']
            far=sum((x-y)**2 for x,y in zip(center,doc['camera']))>doc['lod_distance']**2
            if far:
                culled+=n-n//2
                n//=2
            fits=min(budget-len(live),n)
            dropped+=n-fits
            for _ in range(fits):
                serial+=1
                live.append(spawn(seed,e,tick,serial,origin))
            count+=fits
        totals.update(spawned=count,collisions=len(collisions),dropped=dropped,culled=culled)
        totals['peak_live']=max(len(live),totals['peak_live'])
        output.append({'tick':tick,'live':len(live),'spawned':count,'dropped':dropped,'culled':culled,
                       'collisions':collisions,'particles':[decorate(p,emitters[p['emitter']]) for p in live]})
    proof=None
    if gpu:
        need(bool(samples),'No eligible collision-free steps for compute comparison.','MR_VFX_GPU')
        measured=hw_step(samples)
        need(measured['pos_vel']==expected,'Software compute diverges from the CPU states.','MR_VFX_GPU')
        proof={'backend':measured['backend'],'cases':len(samples),'verified':True,'scope':'collision-free-integer-integration'}
    report={'schema':'mossrail.vfx-report/v1','source_sha256':sha256(raw).hexdigest(),'frames':output,
            'totals':dict(totals),'gpu':proof}
    need(len(encode(report))<=16*1024*1024,'Preview report exceeds the output budget.','MR_VFX_BUDGET')
    return report

def template(preset):
    """Return an editable, numerically distinct local emitter starter graph."""
    defaults={
        'fire':([0,9,0],[0,1,0],4,18,12,220,25,'continuous'),
        'smoke':([0,3,0],[0,1,0],3,40,6,0,160,'continuous'),
        'water':([0,12,0],[0,-3,0],5,18,8,40,16,'burst'),
        'dust':([2,2,0],[0,-1,0],3,14,8,0,85,'burst'),
        'magic':([0,0,0],[0,1,0],7,20,16,220,22,'burst'),
        'impact':([3,1,0],[0,-3,0],8,10,6,170,8,'burst'),
        'weather':([0,-4,0],[0,-1,0],3,35,4,5,40,'continuous')
    }
    need(type(preset) is str and preset in defaults,'Unknown VFX preset.')
    v,a,spread,life,frames,light,density,kind=defaults[preset]
    shape={'kind':'point','lo':[0,0,0],'hi':[0,0,0]}
    if kind=='continuous':
        shape={'kind':'surface','lo':[-6,0,-6],'hi':[6,0,6]}
    return {'schema':'mossrail.vfx-graph/v1','ticks':28,'seed':73,'particle_budget':32,
            'camera':[0,0,0],'lod_distance':128,'boxes':[],'emitters':[
                {'id':preset,'preset':preset,'trigger':{'kind':kind,**({'period':4} if kind=='continuous' else {'tick':0})},
                 'shape':shape,'count':6,'life':life,'velocity':v,'spread':spread,'accel':a,
                 'wind':[1,0,0] if preset in ('weather','smoke') else [0,0,0],
                 'turbulence':1 if kind=='continuous' else 0,'radius':0,'bounce_ppm':420000,
                 'frames':frames,'trail':4 if preset in ('water','magic','impact') else 1,
                 'light':light,'density':density,'scale_curve':[[0,1024],[1000000,0]]}]}
