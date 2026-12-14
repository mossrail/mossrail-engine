"""Rigid FK and analytic two-link constraints on posed bone chains."""
from copy import deepcopy
from math import sqrt
from mossrail_document import Fault
from mossrail_anim3d_blend import qmul,qinv,qrot,qbetween,unit,dot,cross,IDENTITY

def need(ok,msg):
    if not ok:
        raise Fault('MR_ANIM3D_IK',msg)
def sub(a,b):
    return [x-y for x,y in zip(a,b)]
def add(a,b):
    return [x+y for x,y in zip(a,b)]
def mul(v,k):
    return [x*k for x in v]
def norm(v):
    return sqrt(dot(v,v))
def orth(v):
    i=min(range(3),key=lambda j:abs(v[j]))
    return unit(cross(v,[int(i==j) for j in range(3)]))

def solve(pose,joints,constraints):
    out=deepcopy(pose)
    parents={j['id']:j.get('parent') for j in joints}
    need(len(parents)==len(joints) and parents.keys()==out.keys() and
         all(p is None or p in parents for p in parents.values()),'Invalid IK hierarchy.')
    need(all(t['scale']==[1,1,1] for t in out.values()),'Rigid IK requires unit scale; native FK accepts general transforms.')
    order=[]
    pending=set(parents)
    while pending:
        ready=sorted(k for k in pending if parents[k] not in pending)
        need(bool(ready),'IK hierarchy contains a cycle.')
        order+=ready;pending.difference_update(ready)

    def world():
        g={}
        for j in order:
            p,q=g.get(parents[j],([0,0,0],IDENTITY))
            t=out[j]
            g[j]=add(p,qrot(q,t['translation'])),unit(qmul(q,t['rotation']))
        return g
    def aim(g,j,source,target):
        q=g[j][1];pq=g.get(parents[j],(None,IDENTITY))[1]
        out[j]['rotation']=unit(qmul(qinv(pq),qmul(qbetween(source,target),q)))
    receipts=[]
    for c in constraints:
        g=world()
        if c['kind']=='look-at':
            j=c['joint'];target=c['target']
            need(j in g,'Unknown look-at joint.')
            p,q=g[j];delta=sub(target,p)
            need(norm(delta)>1e-12,'Look-at target coincides with joint.')
            aim(g,j,qrot(q,[1,0,0]),delta)
            forward=qrot(world()[j][1],[1,0,0])
            receipts.append({'kind':'look-at','joint':j,'target':target,'forward':forward,
                             'residual':norm(sub(forward,unit(delta)))})
            continue
        root,mid,end=(c[k] for k in ('root','mid','end'))
        need(all(k in g for k in (root,mid,end)) and parents[mid]==root and parents[end]==mid,'Invalid IK chain.')
        a,b,e=(g[k][0] for k in (root,mid,end))
        l1,l2=norm(sub(b,a)),norm(sub(e,b))
        need(min(l1,l2)>1e-9,'Cannot solve zero-length IK bones.')
        target,pole=c['target'],c['pole']
        delta=sub(target,a);r=norm(delta)
        direction=unit(delta) if r>1e-12 else unit(sub(b,a))
        length=max(abs(l1-l2),min(l1+l2,r))
        goal=add(a,mul(direction,length))
        hint=sub(pole,a)
        bend=sub(hint,mul(direction,dot(hint,direction)))
        perp=unit(bend) if norm(bend)>1e-10 else orth(direction)
        d=(l1*l1-l2*l2+length*length)/(2*length) if length>1e-12 else 0
        elbow=add(a,add(mul(direction,d),mul(perp,sqrt(max(0,l1*l1-d*d)))))
        aim(g,root,sub(b,a),sub(elbow,a))
        g=world()
        aim(g,mid,sub(g[end][0],g[mid][0]),sub(goal,g[mid][0]))
        endpoint=world()[end][0]
        receipts.append({'kind':'two-bone','root':root,'mid':mid,'end':end,'target':target,
                         'clamped_target':goal,'endpoint':endpoint,'clamped':abs(length-r)>1e-9,
                         'residual':norm(sub(endpoint,target))})
    return out,receipts
