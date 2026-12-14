"""Integer scale curves and technical X/Z ribbon strips."""
from math import isqrt

def interpolate(knots,time):
    if time<=knots[0][0]:
        return knots[0][1]
    for (a,lo),(b,hi) in zip(knots,knots[1:]):
        if time<=b:
            return (lo*(b-time)+hi*(time-a))//(b-a)
    return knots[-1][1]

def strip(points,width):
    if len(points)<2:
        return []
    result=[];side=(1,0)
    for i,p in enumerate(points):
        a,b=points[max(0,i-1)],points[min(i+1,len(points)-1)]
        candidate=(-(b[2]-a[2]),b[0]-a[0])
        if any(candidate):
            if sum(x*y for x,y in zip(side,candidate))<0:
                candidate=tuple(-x for x in candidate)
            side=candidate
        denom=isqrt(sum(v*v for v in side)<<24)
        dx,dz=((-1 if s<0 else 1)*((abs(s)*width*4096+denom//2)//denom) for s in side)
        result.append({'left':[p[0]+dx,p[1],p[2]+dz],'right':[p[0]-dx,p[1],p[2]-dz]})
    return result

def decorate(particle,emitter):
    p=list(particle['pos']);v=list(particle['velocity'])
    age,life=particle['age'],particle['life']
    frames,length=emitter['frames'],emitter['trail']
    points=[list(q) for q in particle['trail']]
    if not points or points[-1]!=p:
        points.append(p[:])
    points=points[-length:] if length else []
    scale=interpolate(emitter['scale_curve'],age*1_000_000//life)
    return {**particle,'pos':p,'velocity':v,'trail':points,'preset':emitter['preset'],
            'flipbook_frame':min(frames-1,age*frames//life),'scale':scale,
            'light':emitter['light']*(life-age)//life,'density':emitter['density']*(life-age)//life,
            'ribbon':strip(points,(scale+63)//64)}
