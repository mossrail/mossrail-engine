"""MossRig rigid-joint authoring, CPU skinning, and reusable JSON exchange."""
import argparse
import json
import math
from pathlib import Path
from mossrail_anim3d_blend import IDENTITY, dot, qbetween, qinv, qmul, qrot, unit
from mossrail_anim3d_ik import add, sub, mul, norm
from mossrail_anim3d_retarget import retarget

def check(ok,msg):
    if not ok: raise ValueError(msg)

def vec(v,n):
    check(isinstance(v,list) and len(v)==n and all(type(x) in (int,float) and -1e6<=x<=1e6 for x in v),'invalid bounded vector')
    return v

def axisq(axis,angle):
    return [*mul(unit(axis),math.sin(angle/2)),math.cos(angle/2)]

def fk(rig, rotations):
    check(isinstance(rig,list) and 1<=len(rig)<=512,'invalid bone count')
    check(isinstance(rotations,dict),'expected bone rotation map')
    world={}
    for b in rig:
        k=b['id']; parent=b.get('parent')
        check(isinstance(k,str) and k and k not in world and (parent is None or parent in world),'duplicate bone or parent not before child')
        p,q=world.get(parent,([0,0,0],IDENTITY))
        v=vec(b['offset'],3)
        roll=vec([b.get('roll',0)],1)[0]
        bind=axisq([1,0,0],roll)
        delta=unit(vec(rotations.get(k,IDENTITY),4))
        limit=b.get('hinge')
        if limit:
            a=unit(vec(limit['axis'],3))
            lo,hi=vec(limit['radians'],2)
            check(-math.pi<=lo<=hi<=math.pi,'invalid hinge bounds')
            projected=dot(delta[:3],a)
            theta=(2*math.atan2(projected,delta[3])+math.pi)%(2*math.pi)-math.pi
            delta=axisq(a,min(hi,max(lo,theta)))
        world[k]=(add(p,qrot(q,v)),unit(qmul(q,qmul(bind,delta))))
    check(rotations.keys()<=world.keys(),'unknown rotation bone')
    return world

def solve(rig, rotations, chain, target, algorithm, steps=64):
    target=vec(target,3)
    check(algorithm in ('ccd','fabrik') and type(steps) is int and 1<=steps<=256,'invalid solver')
    check(isinstance(chain,list) and 2<=len(chain)<=64 and all(isinstance(k,str) for k in chain) and len(set(chain))==len(chain),'invalid chain')
    out=dict(rotations)
    by={b['id']:b for b in rig}
    start=fk(rig,out)
    check(chain[0] in by and all(k in by and by[k].get('parent')==p for p,k in zip(chain,chain[1:])),'chain must be contiguous')
    lens=[norm(sub(start[b][0],start[a][0])) for a,b in zip(chain,chain[1:])]
    check(min(lens)>1e-8,'zero-length chain edge')
    def aim(g,k,u,v):
        if min(norm(u),norm(v))<1e-10: return
        parent=by[k].get('parent')
        basis=qmul(g[parent][1] if parent else IDENTITY,axisq([1,0,0],by[k].get('roll',0)))
        out[k]=unit(qmul(qinv(basis),qmul(qbetween(u,v),g[k][1])))
    def direction(v,fallback):
        return unit(v) if norm(v)>1e-10 else unit(fallback)
    for _ in range(steps):
        g=fk(rig,out)
        if norm(sub(g[chain[-1]][0],target))<1e-7: break
        if algorithm=='ccd':
            for k in reversed(chain[:-1]):
                g=fk(rig,out)
                aim(g,k,sub(g[chain[-1]][0],g[k][0]),sub(target,g[k][0]))
        else:
            pos=[g[k][0] for k in chain]; anchor=pos[0]
            rest=[sub(b,a) for a,b in zip(pos,pos[1:])]
            pos[-1]=target
            for i in reversed(range(len(lens))):
                pos[i]=add(pos[i+1],mul(direction(sub(pos[i],pos[i+1]),mul(rest[i],-1)),lens[i]))
            pos[0]=anchor
            for i,L in enumerate(lens):
                pos[i+1]=add(pos[i],mul(direction(sub(pos[i+1],pos[i]),rest[i]),L))
            for i,k in enumerate(chain[:-1]):
                g=fk(rig,out)
                aim(g,k,sub(g[chain[i+1]][0],g[k][0]),sub(pos[i+1],g[k][0]))
    # Report actual constrained endpoint, never the unconstrained FABRIK target.
    g=fk(rig,out)
    return out,norm(sub(g[chain[-1]][0],target))

def weights(values,bones,limit):
    check(isinstance(values,dict) and values.keys()<=bones and type(limit) is int and 1<=limit<=16,'invalid weight map or influence cap')
    check(all(type(x) in (int,float) and 0<=x<=1e6 for x in values.values()),'invalid weight')
    keep=sorted(((k,w) for k,w in values.items() if w>0),key=lambda a:(-a[1],a[0]))[:limit]
    total=sum(x[1] for x in keep)
    check(total>0,'vertex has zero weights')
    return {k:(w if abs(total-1)<1e-15 else w/total) for k,w in keep}

def skin(rig,rotations,vertices,rows,mode='dq',cap=4):
    check(mode in ('linear','dq') and len(vertices)==len(rows)<=200000,'invalid skin mode or vertex count')
    bind,pose=fk(rig,{}),fk(rig,rotations)
    transforms={}
    for k,(p,q) in pose.items():
        o,b=bind[k]; r=unit(qmul(q,qinv(b))); t=sub(p,qrot(r,o))
        transforms[k]=(r,t,mul(qmul([*t,0],r),.5))
    result=[]
    for v,row in zip(vertices,rows):
        v=vec(v,3); w=weights(row,transforms.keys(),cap)
        if mode=='linear':
            terms=[mul(add(qrot(transforms[k][0],v),transforms[k][1]),a) for k,a in w.items()]
            result.append(list(map(sum,zip(*terms))));continue
        ref=transforms[next(iter(w))][0];r=[0.]*4;d=[0.]*4
        for k,a in w.items():
            real,_,dual=transforms[k]
            signed=a if dot(real,ref)>=0 else -a
            r=add(r,mul(real,signed));d=add(d,mul(dual,signed))
        length=norm(r); check(length>1e-10,'degenerate quaternion blend')
        r=mul(r,1/length); d=mul(d,1/length)
        d=sub(d,mul(r,dot(r,d)))
        result.append(add(qrot(r,v),mul(qmul(d,qinv(r))[:3],2)))
    return result

def run(d):
    rig=d['bones']; vertices=d['vertices']; cap=d.get('cap',4); bones=fk(rig,{}).keys()
    rows=[weights(w,bones,cap) for w in d['weights']]
    rotations=d.get('rotations',{}); other=d.get('retarget')
    if other:
        src=other['source']; fk(src,{})
        def local(b,delta):
            return {'translation':b['offset'],'rotation':qmul(axisq([1,0,0],b.get('roll',0)),delta),'scale':[1,1,1]}
        srest={b['id']:local(b,IDENTITY) for b in src}
        trest={b['id']:local(b,IDENTITY) for b in rig}
        fk(src,other['rotations'])
        source={b['id']:local(b,other['rotations'].get(b['id'],IDENTITY)) for b in src}
        mapped=retarget(source,srest,trest,other['map'],1)
        rotations={k:qmul(qinv(trest[k]['rotation']),v['rotation']) for k,v in mapped.items()}
    for p in d.get('paint',[]):
        center=vec(p['center'],3); radius,strength=vec([p['radius'],p['strength']],2); bone=p['bone']
        check(radius>0 and -1<=strength<=1 and bone in bones,'invalid weight brush')
        for i,v in enumerate(vertices):
            distance=norm(sub(vec(v,3),center))
            if distance>=radius: continue
            row=dict(rows[i]);row[bone]=max(0,min(1,row.get(bone,0)+strength*(1-distance/radius)))
            rows[i]=weights(row,bones,cap)
    residual=None
    if 'ik' in d:
        t=d['ik'];rotations,residual=solve(rig,rotations,t['chain'],t['target'],t['solver'])
    triangles=d.get('triangles',[])
    check(isinstance(triangles,list) and len(triangles)<=400000 and
          all(isinstance(t,list) and len(t)==3 and
              all(type(i) is int and 0<=i<len(vertices) for i in t) and len(set(t))==3 for t in triangles),'invalid triangle')
    pose=fk(rig,rotations)
    return {'schema':'mossrig/1','triangles':triangles,'bones':rig,'vertices':vertices,'weights':rows,'cap':cap,
            'rotations':rotations,'posed':pose,'skinned':skin(rig,rotations,vertices,rows,d.get('skin','dq'),cap),
            'skin':d.get('skin','dq'),'residual':residual}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args()
    try:
        check(a.input.stat().st_size<=32*1024*1024,'rig exceeds input budget')
        check(a.input.resolve()!=a.output.resolve(),'cannot overwrite rig input')
        result=run(json.loads(a.input.read_text()))
        with a.output.open('x') as f: json.dump(result,f,allow_nan=False,separators=(',',':'))
    except (ValueError,KeyError,TypeError,OSError) as e: p.exit(2,'MossRig: '+str(e)+'\n')
if __name__=='__main__':main()
