"""Deterministic abstract arena movement and swept hurtboxes."""
from fractions import Fraction
from math import isqrt

def dist2(a,b):
    return sum((x-y)**2 for x,y in zip(a,b))

def advance(start,dest,distance):
    if distance<=0:
        return tuple(start)
    length2=dist2(start,dest)
    if length2<=distance*distance:
        return tuple(dest)
    delta=tuple(y-x for x,y in zip(start,dest))
    d=[(-1 if n<0 else 1)*isqrt((abs(n)*distance)**2//length2) for n in delta]
    if not any(d):
        i=max(range(3),key=lambda j:abs(delta[j]))
        d[i]=-1 if delta[i]<0 else 1
    return tuple(a+b for a,b in zip(start,d))

def _entry(start,end,pos,radius):
    low,high=Fraction(0),Fraction(1)
    for a,b,p in zip(start,end,pos):
        lo,hi=p-radius,p+radius
        delta=b-a
        if delta==0:
            if not lo<=a<=hi:
                return None
            continue
        e,l=sorted((Fraction(lo-a,delta),Fraction(hi-a,delta)))
        low,high=max(low,e),min(high,l)
        if low>high:
            return None
    return low

def hit_order(start,end,actors,expanded=0):
    hits=[]
    for actor in actors:
        if actor.get('life',1)>0:
            entry=_entry(start,end,actor['pos'],actor['radius']+expanded)
            if entry is not None:
                hits.append((entry,actor['id']))
    return [ident for _,ident in sorted(hits)]

def near(origin,actors,radius):
    return sorted(a['id'] for a in actors if a.get('life',1)>0 and
                  dist2(origin,a['pos'])<=(radius+a['radius'])**2)
