"""Bounded deterministic fixed-tick scheduling lab, not a replacement physics engine."""
import hashlib
import json
import re
from mossrail_document import Fault

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,31}\Z')
FIELDS = {'ticks','near_radius','far_period','camera','bodies','impulses'}


def need(ok, msg, code='MR_OPTIMIZE_SCHEDULE'):
    if not ok:
        raise Fault(code,msg)


def integer(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def point(v,lo,hi):
    return type(v) is list and len(v)==2 and all(integer(k,lo,hi) for k in v)


def digest(value):
    return hashlib.sha256(json.dumps(value,separators=(',',':'),sort_keys=True).encode('ascii')).hexdigest()


def validate(spec):
    need(type(spec) is dict and set(spec)==FIELDS,'Expected exact scheduling scenario fields.')
    ticks,radius,period = (spec[k] for k in ('ticks','near_radius','far_period'))
    need(integer(ticks,1,240) and integer(radius,1,8192) and integer(period,2,32),'Schedule bounds exceeded.')
    camera = spec['camera']
    need(type(camera) is list and len(camera) in (1,ticks)
         and all(point(p,-100000,100000) for p in camera),'Expected one camera position or one per tick.')
    rows = spec['bodies']
    need(type(rows) is list and 1<=len(rows)<=64,'Expected 1–64 simulation bodies.')
    bodies={}
    for row in rows:
        need(type(row) is dict and set(row)=={'id','position','velocity','grounded'},'Invalid body fields.')
        ident,p,v,g=(row[k] for k in ('id','position','velocity','grounded'))
        need(type(ident) is str and ID.fullmatch(ident) and ident not in bodies
             and point(p,-100000,100000) and p[1]>=0 and point(v,-128,128)
             and type(g) is bool and (not g or p[1]==0 and v[1]==0),'Invalid or duplicate body.')
        bodies[ident]=(*p,*v,g)
    pending={}
    impulses=spec['impulses']
    need(type(impulses) is list and len(impulses)<=512,'Too many scheduled impulses.')
    for item in impulses:
        need(type(item) is dict and set(item)=={'tick','id','delta'},'Invalid impulse fields.')
        t,key,imp=(item[k] for k in ('tick','id','delta'))
        need(integer(t,0,ticks-1) and type(key) is str and key in bodies
             and point(imp,-128,128) and (t,key) not in pending,'Invalid or duplicate impulse.')
        pending[t,key]=tuple(imp)
    return ticks,radius,period,camera,bodies,pending


def near(p,q,r):
    return abs(p[0]-q[0])+abs(p[1]-q[1])<=r


def simulate(plan, optimized):
    ticks,radius,period,camera,initial,impulses = plan
    bodies=dict(initial)
    ids=sorted(bodies)
    slot={key:i for i,key in enumerate(ids)}
    ops={k:0 for k in ('integrations','sleep_skips','wakeups','crowd_queries','crowd_checks',
                     'network_messages','network_batches','critical_updates','background_updates')}
    awake=set(ids)
    critical=[]; physical=[]; virtual_wire=[]
    for tick in range(ticks):
        p=camera[0 if len(camera)==1 else tick]
        # Force before sleep classification, so the exact baseline trajectory is preserved.
        for key in ids:
            x,y,vx,vy,ground = bodies[key]
            dx,dy=impulses.get((tick,key),(0,0))
            sleep_ok=ground and vx==vy==dx==dy==0
            if optimized and sleep_ok:
                awake.discard(key); ops['sleep_skips']+=1
                continue
            if key not in awake:
                awake.add(key); ops['wakeups']+=1
            vx+=dx; vy+=dy
            if not ground or vy>0:
                vy-=1
            x+=vx; y+=vy
            ground=y<=0
            if ground:
                y=vy=0
            bodies[key]=(x,y,vx,vy,ground)
            ops['integrations']+=1
        rows=[]; messages=[]; shared={}
        order=sorted(ids,key=lambda i:(not near(bodies[i],p,radius),i)) if optimized else ids
        for key in order:
            x,y,*_=bodies[key]
            close=near((x,y),p,radius)
            if not close and optimized and (tick+slot[key])%period:
                continue
            col='critical_updates' if close else 'background_updates'
            ops[col]+=1
            where=(x,y)
            if not optimized or where not in shared:
                ops['crowd_queries']+=1
                # Counts other bodies in an exact local neighborhood. One query can be shared
                # by co-located bodies because every one removes exactly its own presence.
                density=sum(near(where,bodies[j],4) for j in ids)-1
                ops['crowd_checks']+=len(ids)
                if optimized:
                    shared[where]=density
            else:
                density=shared[where]
            if close:
                rows.append((key,bodies[key],density))
                messages.append((key,bodies[key],density))
        # In-memory transport. Chunks differ; receiving flattens exactly in original order.
        if messages:
            chunks=[messages] if optimized else [[item] for item in messages]
            ops['network_batches']+=len(chunks)
            ops['network_messages']+=len(messages)
            virtual_wire.append((tick,[item for chunk in chunks for item in chunk]))
        physical.append(tuple(bodies.items()))
        critical.append(rows)
    return {'operations':ops,'physics_sha256':digest(physical),'critical_sha256':digest(critical),
            'virtual_delivery_sha256':digest(virtual_wire),
            'bodies':{key:{'position':list(bodies[key][:2]),'velocity':list(bodies[key][2:4]),'grounded':bodies[key][4]}
                      for key in ids}}


def run(root,spec):
    """Compare actual bounded lab operations with identical physical/critical outputs."""
    checked=validate(spec)
    base,opt=simulate(checked,False),simulate(checked,True)
    checks={k:base[k]==opt[k] for k in ('physics_sha256','critical_sha256','virtual_delivery_sha256')}
    need(all(checks.values()),'Optimization changed a critical observation.','MR_OPTIMIZE_DIVERGENCE')
    measured=('integrations','crowd_queries','crowd_checks','network_batches','background_updates')
    return {'schema':'mossrail.optimize-schedule/v1','ticks':checked[0],'baseline':base,'optimized':opt,
            'invariants':checks,
            'operation_savings':{k:base['operations'][k]-opt['operations'][k] for k in measured},
            'scope':'integer-floor-physics-and-local-crowd-lab',
            'external_network_used':False}
