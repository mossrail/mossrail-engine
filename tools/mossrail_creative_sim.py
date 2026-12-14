"""MossSim bounded deterministic CPU XPBD and periodic 2D finite-volume solver."""
import argparse,json,math
from itertools import combinations
from pathlib import Path
import numpy as np
from mossrail_anim3d_stream import pack
from mossrail_creative_rig3d import check,vec

def ieee(x,lo,hi):
    check(type(x) in (int,float) and lo<=x<=hi,'invalid simulation parameter');return x
def integer(x,lo,hi):
    check(type(x) is int and lo<=x<=hi,'invalid simulation integer');return x
def volume(q):
    a,b,c,d=q;return np.dot(b-a,np.cross(c-a,d-a))/6
def pbd(d,frames,dt):
    nodes=d['particles']; check(1<=len(nodes)<=128,'particle quota')
    x=np.array([vec(p['x'],3) for p in nodes],float)
    v=np.array([vec(p.get('v',[0,0,0]),3) for p in nodes],float)
    w=np.array([ieee(p.get('inverse_mass',1),0,100) for p in nodes])
    radii=np.array([ieee(p.get('radius',.01),0,1) for p in nodes]);floor=ieee(d.get('floor',0),-100,100)
    gravity=np.array(vec(d.get('gravity',[0,-9.81,0]),3))
    spheres=[(np.array(vec(s['center'],3)),ieee(s['radius'],.001,10)) for s in d.get('spheres',[])]
    check(len(spheres)<=8,'collider quota');fixed=x.copy()
    edges=[]; tets=[]; bodies=[];membership={}
    for group in d.get('groups',[]):
        ids=group['indices']; kind=group['kind']
        check(1<=len(ids)<=64 and kind in ('cloth','hair','soft','rigid','particles') and
              all(type(i) is int and 0<=i<len(x) for i in ids) and len(set(ids))==len(ids),'invalid particle group')
        comp=ieee(group.get('compliance',0),0,.1)
        if kind=='rigid':
            check(4<=len(ids)<=16 and np.all(w[ids]>0) and not any(i in membership for i in ids),'rigid cluster needs four free disjoint particles')
            shape=x[ids]; mass=1/w[ids]; c=np.average(shape,axis=0,weights=mass)
            centered=shape-c
            check(np.linalg.matrix_rank(centered)>=3,'rigid cluster must span 3D')
            for i in ids:membership[i]=len(bodies)
            bodies.append((ids,mass,centered))
        pairs=group.get('links',[])
        if kind=='hair' and not pairs:pairs=list(zip(ids,ids[1:]))+list(zip(ids,ids[2:]))
        for i,j in pairs:
            check(i in ids and j in ids and i!=j,'invalid XPBD edge')
            l=np.linalg.norm(x[i]-x[j]);check(l>1e-8,'zero rest length')
            edges.append((i,j,l,comp))
        for t in group.get('tetrahedra',[]):
            check(kind=='soft' and len(t)==4 and len(set(t))==4 and all(i in ids for i in t),'invalid tetrahedron')
            start=volume(x[t]);check(abs(start)>1e-8,'zero rest volume')
            tets.append((t,start,comp))
    check(len(edges)<=384 and len(tets)<=64,'constraint quota')
    pairs=[(i,j) for i,j in combinations(range(len(x)),2) if membership.get(i,-1)!=membership.get(j,-2)
           and d.get('self_collision',False)]
    damp=ieee(d.get('damping',.005),0,.2);substeps=integer(d.get('substeps',2),1,8)
    passes=integer(d.get('iterations',7),1,16);h=dt/substeps
    check(frames*substeps*passes*(len(edges)+len(pairs)+1)<=2_000_000,'XPBD operation budget')
    contacts=0; result=[]
    for f in range(frames):
        for _ in range(substeps):
            old=x.copy();v[w>0]+=gravity*h;v[w>0]*=1-damp;x[w>0]+=v[w>0]*h
            lam=np.zeros(len(edges));tetlam=np.zeros(len(tets))
            for iteration in range(passes):
                for k,(i,j,L,c) in enumerate(edges):
                    delta=x[i]-x[j];l=math.hypot(*delta);alpha=c/(h*h);den=w[i]+w[j]+alpha
                    if l<1e-12 or den<1e-15:continue
                    change=(-(l-L)-alpha*lam[k])/den;lam[k]+=change
                    shift=delta*(change/l);x[i]+=w[i]*shift;x[j]-=w[j]*shift
                for k,(idx,target,c) in enumerate(tets):
                    a,b,c0,e=x[idx];g=np.zeros((4,3))
                    g[1]=np.cross(c0-a,e-a)/6;g[2]=np.cross(e-a,b-a)/6;g[3]=np.cross(b-a,c0-a)/6;g[0]=-g[1:].sum(0)
                    alpha=c/(h*h);mass=w[idx];den=np.dot(mass,np.einsum('ij,ij->i',g,g))+alpha
                    if den<1e-15:continue
                    delta=(-(volume(x[idx])-target)-alpha*tetlam[k])/den;tetlam[k]+=delta;x[idx]+=mass[:,None]*delta*g
                for ids,mass,rest in bodies:
                    center=np.average(x[ids],axis=0,weights=mass)
                    mat=(x[ids]-center).T@(mass[:,None]*rest);a,_,b=np.linalg.svd(mat)
                    pin=np.diag([1,1,np.linalg.det(a@b)])
                    x[ids]=center+rest@(a@pin@b).T
                for i,j in pairs:
                    r=radii[i]+radii[j];ds=x[i]-x[j];length=math.hypot(*ds);den=w[i]+w[j]
                    if length<r and den>0:
                        direction=ds/length if length>1e-10 else np.array([1.,0.,0.])
                        shift=direction*(r-length)/den;x[i]+=shift*w[i];x[j]-=shift*w[j];contacts+=1
                for center,r in spheres:
                    rel=x-center; lengths=np.linalg.norm(rel,axis=1); target=r+radii
                    hit=(lengths<target)&(w>0)
                    for i in np.flatnonzero(hit):
                        x[i]=center+(rel[i]/lengths[i] if lengths[i]>1e-9 else np.array([0.,1.,0.]))*target[i];contacts+=1
                # A rigid cluster is translated as a whole for plane contact.
                for ids,_,_ in bodies:
                    down=max(0,float(np.max(floor+radii[ids]-x[ids,1])))
                    if down:x[ids,1]+=down;contacts+=1
                free=(w>0)&(x[:,1]<floor+radii)
                x[free,1]=(floor+radii)[free];contacts+=int(free.sum())
                x[w==0]=fixed[w==0]
            v=(x-old)/h
            check(np.isfinite(x).all() and np.max(np.abs(v))<500,'unstable XPBD scene')
        result.append({'positions':x.tolist(),'speed':float(np.linalg.norm(v,axis=1).max()),
              'edge_error':max((abs(float(np.linalg.norm(x[i]-x[j]))-L) for i,j,L,_ in edges),default=0),
              'volume_errors':[abs(float(volume(x[idx]))-L)/abs(L) for idx,L,_ in tets],
              'plane_penetration':max(0,float(np.max(floor+radii-x[:,1]))),
              'sphere_penetration':max((max(0,float(np.max(r+radii-np.linalg.norm(x-c,axis=1)))) for c,r in spheres),default=0)})
    return result,contacts

def fluid(d,frames,dt):
    n=integer(d['side'],8,48);step=1/n
    p=np.indices((n,n),dtype=float)+.5;X,Y=p/n
    channels={k:np.zeros((n,n)) for k in ('liquid','smoke','heat','fuel')}
    for obj in d['puffs']:
        x,y=vec(obj['center'],2);r=ieee(obj['radius'],.01,.75)
        blob=np.exp(-((X-x)**2+(Y-y)**2)/(r*r))
        for k,v in obj['values'].items():channels[k]+=blob*ieee(v,0,2)
    u=np.sin(2*np.pi*Y)*ieee(d.get('vortex',.2),0,2)
    v=-np.sin(2*np.pi*X)*d.get('vortex',.2)
    buoy=ieee(d.get('buoyancy',.25),0,4); burn=ieee(d.get('burn_rate',1),0,12)
    old_liquid=channels['liquid'].sum()
    k=4*np.sin(np.pi*np.arange(n)/n)**2/step**2
    denom=-(k[:,None]+k[None,:]);denom[0,0]=1
    def divergence(a,b):return (a-np.roll(a,1,axis=0)+b-np.roll(b,1,axis=1))/step
    def projection(a,b):
        dv=np.fft.fftn(divergence(a,b));dv[0,0]=0
        pressure=np.fft.ifftn(dv/denom).real
        return a-(np.roll(pressure,-1,axis=0)-pressure)/step,b-(np.roll(pressure,-1,axis=1)-pressure)/step
    def advect(q,a,b,h):
        fx=np.where(a>=0,q,np.roll(q,-1,axis=0))*a
        fy=np.where(b>=0,q,np.roll(q,-1,axis=1))*b
        return q-h*divergence(fx,fy)
    result=[];cfl_peak=0.;reacted=0.
    for i in range(frames):
        u,v=projection(u,v+dt*buoy*(channels['heat']+.2*channels['smoke']))
        cfl=dt/step*(np.max(np.abs(u))+np.max(np.abs(v)));passes=max(1,math.ceil(cfl/.65))
        check(passes<=24,'fluid CFL step budget exceeded')
        h=dt/passes;cfl_peak=max(cfl_peak,cfl/passes)
        for _ in range(passes):
            channels={k:advect(q,u,v,h) for k,q in channels.items()}
            u,v=projection(advect(u,u,v,h),advect(v,u,v,h))
            reaction=channels['fuel']*(1-np.exp(-burn*h*np.minimum(1,channels['heat'])))
            channels['fuel']-=reaction;channels['smoke']+=.65*reaction;channels['heat']+=1.2*reaction
            channels['heat']*=math.exp(-.4*h)
            reacted+=float(reaction.sum())
        check(all(np.isfinite(q).all() and q.min()>-1e-8 and q.max()<100 for q in channels.values()),'unstable medium')
        result.append({'medium':{k:q.tolist() for k,q in channels.items()},'liquid_error':float(abs(channels['liquid'].sum()-old_liquid)/max(1e-12,old_liquid)),
          'max_divergence':float(np.abs(divergence(u,v)).max()),'burned':reacted,'cfl':cfl_peak})
    return result

def run(d):
    frames=integer(d['frames'],1,180);dt=ieee(d['dt'],1/240,1/15)
    check('particles' in d or 'fluid' in d,'at least one solver expected')
    solids,contacts=pbd(d,frames,dt) if 'particles' in d else ([{}]*frames,0)
    liquids=fluid(d['fluid'],frames,dt) if 'fluid' in d else [{}]*frames
    return {'backend':'xpbd-3d + finite-volume-periodic-2d','contacts':contacts,
            'stream':pack([dict(a,**b) for a,b in zip(solids,liquids)],8)}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    try:
        check(a.input.stat().st_size<2*1024*1024,'simulation description too large')
        b=json.dumps(run(json.loads(a.input.read_text())),allow_nan=False,separators=(',',':'))
        with a.output.open('x') as f:f.write(b+'\n')
    except (ValueError,KeyError,TypeError,OSError) as e:p.exit(2,'MossSim: '+str(e)+'\n')
