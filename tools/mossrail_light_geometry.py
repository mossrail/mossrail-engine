"""Bounded direction and ray/AABB utilities for lighting probes."""
from math import hypot,isfinite
BIAS=1e-8

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))
def add(a,b):
    return [x+y for x,y in zip(a,b)]
def sub(a,b):
    return [x-y for x,y in zip(a,b)]
def mul(a,k):
    return [x*k for x in a]
def cross(a,b):
    x,y,z=a;u,v,w=b
    return [y*w-z*v,z*u-x*w,x*v-y*u]
def unit(a):
    n=hypot(*a)
    if not isfinite(n) or n==0:
        raise ValueError('Expected nonzero finite direction.')
    return mul(a,1/n)
def reflect(v,n):
    return sub(v,mul(n,2*dot(v,n)))

def cast(origin,direction,max_t,boxes,ignore=None):
    if not isfinite(max_t) or max_t<=BIAS or not any(direction):
        return None
    if not all(isfinite(v) for v in (*origin,*direction)):
        raise ValueError('Expected finite ray components.')
    best=None
    for b in boxes:
        if b['id']==ignore:
            continue
        near,far=float('-inf'),float('inf')
        entry=leave=None;lo,hi=b['lo'],b['hi']
        inside=all(lo[i]<origin[i]<hi[i] for i in range(3))
        for i in range(3):
            o,d=origin[i],direction[i]
            if d==0:
                if not lo[i]<=o<=hi[i]:
                    break
                continue
            v,w=(lo[i]-o)/d,(hi[i]-o)/d
            s=-1 if d>0 else 1
            if v>w:
                v,w=w,v
            if v>near: near,entry=v,(i,s)
            if w<far: far,leave=w,(i,-s)
            if near>far:
                break
        else:
            t,face=(far,leave) if inside else (near,entry)
            if face is not None and BIAS<t<=max_t:
                key=(t,b['id'])
                if best is None or key<best[0]:
                    best=key,b,face
    if best is None:
        return None
    (t,ident),b,(axis,sign)=best
    n=[0,0,0];n[axis]=sign
    return {'id':ident,'t':t,'pos':add(origin,mul(direction,t)),'normal':n,
            'albedo':list(b['albedo']),'emissive':list(b['emissive'])}
