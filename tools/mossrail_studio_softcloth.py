"""Deterministic fixed-step PBD cape grid; no file or rendering side effects."""
import math

MAX_OPS=12_000_000


def _need(ok,msg):
    if not ok:
        raise ValueError(msg)


def _int(v,lo,hi):
    return type(v) is int and lo<=v<=hi


def _num(v,lo,hi):
    return type(v) in (int,float) and lo<=v<=hi


def _vec(v,limit):
    return type(v) in (list,tuple) and len(v)==3 and all(_num(x,-limit,limit) for x in v)


def simulate(spec,frames):
    required={'rows','cols','spacing','substeps','iterations','damping','gravity','stiffness'}
    _need(type(spec) is dict and spec.keys()==required,'Expected an exact cloth profile.')
    rows,cols,spacing,subs,iters,damping,gravity,stiff=(spec[k] for k in
        ('rows','cols','spacing','substeps','iterations','damping','gravity','stiffness'))
    _need(_int(rows,2,24) and _int(cols,2,24) and _num(spacing,.001,10)
          and _int(subs,1,8) and _int(iters,1,24) and _num(damping,0,1)
          and _vec(gravity,1000) and type(stiff) is dict and stiff.keys()=={'stretch','shear','bend'}
          and all(_num(v,0,1) for v in stiff.values()),'Invalid fixed cloth limits or coefficients.')
    _need(type(frames) is list and 1<=len(frames)<=600,'Cloth frame count exceeds budget.')
    count=rows*cols
    constraints=[]; tris=[]
    kinds=((1,0,'stretch'),(0,1,'stretch'),(1,1,'shear'),(-1,1,'shear'),(2,0,'bend'),(0,2,'bend'))
    for y in range(rows):
        for x in range(cols):
            a=y*cols+x
            for dx,dy,kind in kinds:
                nx,ny=x+dx,y+dy
                if 0<=nx<cols and 0<=ny<rows:
                    constraints.append((a,ny*cols+nx,spacing*math.hypot(dx,dy),stiff[kind]))
            if x+1<cols and y+1<rows:
                tris.extend(([a,a+cols,a+1],[a+1,a+cols,a+cols+1]))
    estimated=0
    for f in frames:
        _need(type(f) is dict and f.keys()=={'anchors','gust','spheres'} and
              type(f['anchors']) is list and len(f['anchors'])==cols and all(_vec(v,10000) for v in f['anchors'])
              and _vec(f['gust'],1000) and type(f['spheres']) is list and len(f['spheres'])<=8,
              'Invalid world anchor, gust or collider snapshot.')
        for collider in f['spheres']:
            _need(type(collider) is dict and collider.keys()=={'center','radius'}
                  and _vec(collider['center'],10000) and _num(collider['radius'],.0001,100),
                  'Invalid cloth sphere.')
        checks=count*len(f['spheres'])
        estimated+=subs*(count+iters*(len(constraints)+checks))+len(constraints)+checks
        _need(estimated<=MAX_OPS,'Cloth work budget exceeded.')
    initial=frames[0]['anchors']
    p=[[a[0],a[1]-y*spacing,a[2]] for y in range(rows) for a in initial]
    prev=[v[:] for v in p]
    last=initial; output=[]; total=0
    dt2=(1/(60*subs))**2
    for tick,f in enumerate(frames):
        anchors,gust,spheres=(f[k] for k in ('anchors','gust','spheres'))
        force=[(g+w)*dt2 for g,w in zip(gravity,gust)]
        for sub in range(subs):
            ratio=(sub+1)/subs
            for i,(old,new) in enumerate(zip(last,anchors)):
                p[i]=[a+(b-a)*ratio for a,b in zip(old,new)] if ratio!=1 else list(new)
            for i in range(cols,count):
                cur=p[i]
                p[i]=[x+(x-y)*(1-damping)+a for x,y,a in zip(cur,prev[i],force)]
                prev[i]=cur
            for _ in range(iters):
                for a,b,rest,k in constraints:
                    free_a=int(a>=cols); free_b=int(b>=cols)
                    if not (free_a or free_b) or not k:
                        continue
                    diff=[y-x for x,y in zip(p[a],p[b])]
                    length=math.hypot(*diff)
                    if length<1e-12:
                        diff=[0.,0.,1.]; length=0.
                    else:
                        diff=[x/length for x in diff]
                    scale=(length-rest)*k/(free_a+free_b)
                    if free_a: p[a]=[x+d*scale for x,d in zip(p[a],diff)]
                    if free_b: p[b]=[x-d*scale for x,d in zip(p[b],diff)]
                for i in range(cols,count):
                    for s in spheres:
                        c=s['center']; radius=s['radius']
                        d=[x-y for x,y in zip(p[i],c)]
                        length=math.hypot(*d)
                        if length<radius:
                            normal=[a/length for a in d] if length>1e-12 else [0.,0.,1.]
                            p[i]=[x+a*radius for x,a in zip(c,normal)]
            _need(all(all(math.isfinite(x) and abs(x)<=1e6 for x in v) for v in p),
                  'Cloth simulation exceeded finite position bounds.')
        last=anchors
        penetration=max((max(0.,s['radius']-math.dist(v,s['center'])) for v in p for s in spheres),default=0.)
        error=max(abs(math.dist(p[a],p[b])-rest) for a,b,rest,_ in constraints)
        checks=count*len(spheres)
        operations=subs*(count+iters*(len(constraints)+checks))+len(constraints)+checks
        total+=operations
        output.append({'tick':tick,'positions':[v[:] for v in p],'max_penetration':penetration,
                       'max_constraint_error':error,'finite':True,'operations':operations})
    return {'frames':output,'triangles':tris,'receipt':{'schema':'mossrail.studio-softcloth/v1',
            'clock_hz':60,'vertices':count,'constraints':len(constraints),'operations':total,
            'operation_model':'scheduled-points-constraints-sphere-checks',
            'pinned_indices':list(range(cols)),'collision':'sphere-position-projection-no-self-collision'}}
