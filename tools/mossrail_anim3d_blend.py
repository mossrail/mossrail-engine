"""Local TRS blends; active quaternions use xyzw."""
import math
from mossrail_document import Fault

IDENTITY=[0.,0.,0.,1.]
def need(ok,msg):
    if not ok: raise Fault('MR_ANIM3D_BLEND',msg)
def alpha(w):
    need(type(w) in (int,float) and 0<=w<=1,'Expected blend weight 0..1.')
    return w
def unit(v):
    n=math.hypot(*v)
    need(n>0 and math.isfinite(n),'Expected nonzero finite direction.')
    return [x/n for x in v]
def qinv(q):
    n=math.hypot(*q);need(n>1e-12 and math.isfinite(n),'Expected finite nonzero quaternion.')
    return [((-x if i<3 else x)/n)/n for i,x in enumerate(q)]
def qmul(a,b):
    x,y,z,w=a;u,v,s,t=b
    return [w*u+x*t+y*s-z*v,w*v-x*s+y*t+z*u,w*s+x*v-y*u+z*t,w*t-x*u-y*v-z*s]
def qrot(q,v):
    q=unit(q)
    return qmul(qmul(q,[*v,0.]),qinv(q))[:3]
def dot(a,b):
    return sum(x*y for x,y in zip(a,b))
def cross(a,b):
    x,y,z=a;u,v,w=b
    return [y*w-z*v,z*u-x*w,x*v-y*u]
def qbetween(a,b):
    a,b=unit(a),unit(b)
    co=max(-1.,min(1.,dot(a,b)))
    if co>1-1e-14: return IDENTITY[:]
    if co< -1+1e-14:
        k=min(range(3),key=lambda i:abs(a[i]))
        return [*unit(cross(a,[float(i==k) for i in range(3)])),0.]
    return unit([*cross(a,b),1+co])
def lerp(a,b,w):
    return [x+(y-x)*w for x,y in zip(a,b)]
def slerp(a,b,w):
    a,b=unit(a),unit(b)
    d=dot(a,b)
    if d<0:
        b=[-v for v in b];d=-d
    if d>.9995:
        return unit(lerp(a,b,w))
    t=math.acos(max(0.,min(1.,d)))
    v1,v2=math.sin((1-w)*t)/math.sin(t),math.sin(w*t)/math.sin(t)
    return unit([x*v1+y*v2 for x,y in zip(a,b)])
def trs(a,b,w):
    return {'translation':lerp(a['translation'],b['translation'],w),'rotation':slerp(a['rotation'],b['rotation'],w),
            'scale':lerp(a['scale'],b['scale'],w)}
def blend(a,b,w):
    need(a.keys()==b.keys(),'Cannot blend different bone IDs.')
    return {k:trs(a[k],b[k],alpha(w)) for k in sorted(a)}
def layer(base,extra,rest,weight,mask,mode):
    alpha(weight)
    m=set(mask)
    need(m<=base.keys() and m<=extra.keys() and (mode!='additive' or m<=rest.keys()),'Unknown bones in mask.')
    out={k:{c:list(v) for c,v in t.items()} for k,t in sorted(base.items())}
    for k in sorted(m):
        a,b=base[k],extra[k]
        if mode=='overlay':
            out[k]=trs(a,b,weight)
        else:
            r=rest[k]
            need(all(x>0 for x in r['scale']),'Additive rest scale must be positive.')
            ratio=[x/y for x,y in zip(b['scale'],r['scale'])]
            need(all(1/256<=x<=256 for x in ratio),'Additive scale ratio exceeds bounds.')
            delta=qmul(qinv(unit(r['rotation'])),unit(b['rotation']))
            out[k]={'translation':[x+(y-z)*weight for x,y,z in zip(a['translation'],b['translation'],r['translation'])],
                    'rotation':unit(qmul(unit(a['rotation']),slerp(IDENTITY,delta,weight))),
                    'scale':[x*(1+(y-1)*weight) for x,y in zip(a['scale'],ratio)]}
    return out
