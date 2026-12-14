"""Deterministic bounded property checks and defensive native-input fuzz cases."""

from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


SEED = 0x5A17EA77
FRAMES = 48


class Random32:
    """Stable xorshift32 (test variation, not cryptography)."""
    def __init__(self,seed):
        self.x=seed

    def pick(self,n):
        x=self.x
        x=(x^(x<<13))&0xffffffff
        x^=x>>17
        x=(x^(x<<5))&0xffffffff
        self.x=x
        return x%n


def require(ok,message):
    if not ok:
        raise ValueError(message)


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def write(path,obj):
    raw=canonical(obj)
    path.write_bytes(raw)
    return sha256(raw).hexdigest()


def process(engine,work,*args):
    try:
        p=subprocess.run([str(engine),*map(str,args)],cwd=work,capture_output=True,timeout=12,
                         env={'PATH':'/usr/bin:/bin','LC_ALL':'C'})
    except (OSError,subprocess.TimeoutExpired) as e:
        raise ValueError('Local native properties probe failed to start or exceeded its deadline.') from e
    require(len(p.stdout)<=2*1024*1024 and len(p.stderr)<=64*1024,'Native properties response exceeded its size budget.')
    return p


def make_queries(seed):
    rng=Random32(seed)
    colliders=[]
    for i in range(32):
        colliders.append({'id':i+1,'box':[rng.pick(41)-20,rng.pick(41)-20,1+rng.pick(8),1+rng.pick(8)],
                          'layer':1<<rng.pick(4),'mask':rng.pick(16),'area':rng.pick(4)==0})
    # Explicit coincident bounds pin tie order independently of random distribution.
    for i in (33,34):
        colliders.append({'id':i,'box':[-31,-31,2,2],'layer':16,'mask':1,'area':False})
    queries=[{'type':'raycast','from':[-48,-30.5],'to':[48,-30.5],'mask':16},
             {'type':'overlap','box':[-33,-31,2,2],'mask':16}]
    for i in range(94):
        anchor=colliders[rng.pick(32)]
        x,y,w,h=anchor['box']
        if i%2==0:
            q={'type':'overlap','box':[x+rng.pick(7)-3,y+rng.pick(7)-3,rng.pick(8)+1,rng.pick(8)+1]}
        else:
            axis=rng.pick(2)
            a,b=(-48,48) if rng.pick(2) else (48,-48)
            k=(y if axis==0 else x)+rng.pick(h if axis==0 else w)+.5
            q={'type':'raycast','from':[a,k] if axis==0 else [k,a],
               'to':[b,k] if axis==0 else [k,b]}
        q.update(mask=15 if i%3==0 else rng.pick(16),source_layer=0 if i%4==0 else 1<<rng.pick(4),
                 areas=i%3!=0,bodies=i%5!=0,exclude=[anchor['id']] if i%9==0 else [])
        queries.append(q)
    return {'colliders':colliders,'queries':queries}


def eligible(c,q):
    allowed=bool(c['layer']&q.get('mask',0xffffffff))
    source=q.get('source_layer',0)
    return (allowed and (not source or c['mask']&source) and c['id'] not in q.get('exclude',()) and
            (q.get('areas',False) if c['area'] else q.get('bodies',True)))


def oracle(colliders,q):
    entries=[c for c in colliders if eligible(c,q)]
    if q['type']=='overlap':
        x,y,w,h=q['box']
        # Strict geometric intersection: positive area, not a shared boundary.
        return sorted(c['id'] for c in entries for a,b,p,t in (c['box'],)
                      if min(x+w,a+p)>max(x,a) and min(y+h,b+t)>max(y,b))
    a,b=q['from'],q['to']
    axis=int(a[0]==b[0]);other=1-axis
    direction=1 if b[axis]>a[axis] else -1
    candidates=[]
    for c in entries:
        box=c['box']
        if not box[other]<=a[other]<=box[other]+box[other+2]:
            continue
        side=box[axis] if direction==1 else box[axis]+box[axis+2]
        frac=Fraction(side-a[axis],b[axis]-a[axis])
        if 0<=frac<=1:
            candidates.append((frac,c['id'],side,c['area']))
    if not candidates:
        return None
    t,id_,side,area=min(candidates)
    point=list(a);point[axis]=side
    normal=[0,0];normal[axis]=-direction
    return {'id':id_,'fraction':float(t),'point':point,'normal':normal,'area':area}


def compare(actual,expected,label):
    if type(expected) is dict:
        ok=(type(actual) is dict and expected.keys()==actual.keys() and actual['id']==expected['id'] and
            actual['normal']==expected['normal'] and actual['area'] is expected['area'] and
            math.isclose(actual['fraction'],expected['fraction'],abs_tol=1e-11) and len(actual['point'])==2 and
            all(math.isclose(x,y,abs_tol=1e-10) for x,y in zip(actual['point'],expected['point'])))
    else:
        ok=actual==expected
    require(ok,f'Native geometry differs from its exact scoped oracle ({label}).')


def physics(engine,work):
    source=make_queries(SEED)
    file=work/'valid.json'
    sha=write(file,source)
    p=process(engine,work,'physics-query',file)
    require(p.returncode==0 and not p.stderr,'Native physics query batch did not succeed.')
    actual=json.loads(p.stdout)['results']
    oracle_results=[oracle(source['colliders'],q) for q in source['queries']]
    require(len(actual)==len(oracle_results),'Native query batch lost results.')
    for i,(a,b) in enumerate(zip(actual,oracle_results)):
        compare(a,b,f'query {i}; seed {SEED}')

    shifted=deepcopy(source)
    shift=(13,-7)
    def point(a):
        return [a[0]+shift[0],a[1]+shift[1],*a[2:]]
    for c in shifted['colliders']:
        c['box']=point(c['box'])
    shifted['colliders'].reverse()
    for q in shifted['queries']:
        for attr in ('box','from','to'):
            if attr in q:
                q[attr]=point(q[attr])
    shifted_file=work/'translated.json'; shifted_sha=write(shifted_file,shifted)
    q=process(engine,work,'physics-query',shifted_file)
    require(q.returncode==0 and not q.stderr,'Native translated physics query batch did not succeed.')
    translated=json.loads(q.stdout)['results']
    require(len(translated)==len(actual),'Translated physics batch lost results.')
    for i,(a,b) in enumerate(zip(translated,oracle_results)):
        compare(a,{**b,'point':point(b['point'])} if type(b) is dict else b,f'translated query {i}; seed {SEED}')

    good_c={'id':1,'box':[0,0,2,2]};good_q={'type':'overlap','box':[0,0,2,2]}
    mutants={
        'negative_extent':([{'id':1,'box':[0,0,-1,2]}],[good_q]),
        'repeated_id':([good_c,good_c],[good_q]),
        'invalid_filter':([good_c],[{**good_q,'mask':-1}]),
        'unknown_query':([good_c],[{**good_q,'type':'unsupported'}]),
        'point_arity':([good_c],[{'type':'raycast','from':[0],'to':[2,2]}]),
    }
    for name,(cs,qs) in mutants.items():
        path=work/(name+'.json')
        write(path,{'colliders':cs,'queries':qs})
        r=process(engine,work,'physics-query',path)
        require(r.returncode==2 and not r.stdout and b'physics-query:' in r.stderr,
                f'Native physics rejected-input contract failed ({name}).')
    return {'input_sha256':sha,'translated_sha256':shifted_sha,'oracle_queries':len(actual),
            'translation_queries':len(translated),'rays':sum(q['type']=='raycast' for q in source['queries']),
            'ray_hits':sum(isinstance(x,dict) for x in actual),'overlap_hits':sum(isinstance(x,list) and bool(x) for x in actual),
            'invalid_cases_rejected':list(mutants),'dimensions':'axis-aligned 2D rectangles, cardinal segments, layer/area filters'}


def replay(root,engine,work):
    rng=Random32(SEED)
    project=root/'demos/portable/ronda-neon/project.json'
    events=[{'frame':0,'keys':['right']}]
    for frame in range(4,FRAMES,4):
        events.append({'frame':frame,'keys':list(((),('left',),('right',),('up',),('down',),('interact',))[rng.pick(6)])})
    source=work/'replay-input.json'
    pin=write(source,{'events':events})
    observed=[]
    for name in ('replay-a','replay-b'):
        out=work/name
        p=process(engine,work,'--project',project,'--input',source,'--frames',FRAMES,'--headless',1,'--ecs',1,'--out',out)
        require(p.returncode==0 and not p.stderr,'The native replay could not run.')
        frames,ecs=[(out/artifact).read_bytes() for artifact in ('telemetry.json','world.ecs.json')]
        require(0<len(frames)<=2*1024*1024 and 0<len(ecs)<=2*1024*1024,'Replay output exceeded the bounded receipt budget.')
        trace=json.loads(frames)['frames']
        require([f['frame'] for f in trace]==list(range(FRAMES)),'Replay omitted or duplicated a simulation frame.')
        require(bool(json.loads(ecs)),'Replay ECS snapshot was empty.')
        observed.append((frames,ecs))
    require(observed[0]==observed[1],'Same seed-generated input did not reproduce exact telemetry and ECS.')
    invalid=work/'replay-invalid.json'
    write(invalid,{'events':[{'frame':0,'keys':['right','right']}]})
    p=process(engine,work,'--validate',project,'--input',invalid)
    require(p.returncode==1 and not p.stdout and b'duplicate input key' in p.stderr,
            'Native validation failed to reject a repeated key in a frame.')
    return {'project':'demos/portable/ronda-neon/project.json','frames_per_run':FRAMES,'runs':2,
            'input_events':len(events),'input_sha256':pin,'telemetry_sha256':sha256(observed[0][0]).hexdigest(),
            'ecs_sha256':sha256(observed[0][1]).hexdigest(),'byte_identical':True,'invalid_cases_rejected':['duplicate_key'],
            'seed_scope':'test input generation; native project seed unchanged'}


def run(root:Path,engine:Path,temp:Path)->dict:
    root,engine,temp=Path(root).resolve(),Path(engine).resolve(),Path(temp).resolve()
    with TemporaryDirectory(prefix='native-properties-',dir=temp) as scratch:
        work=Path(scratch)
        a,b=physics(engine,work),replay(root,engine,work)
    return {'status':'passed','seed':SEED,'generator':'xorshift32-v1','physics':a,'replay':b,
            'scope':'Deterministic bounded functional tests; invalid schema inputs only, no security exploit tests or global coverage claim.'}
