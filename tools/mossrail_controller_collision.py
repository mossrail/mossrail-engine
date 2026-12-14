"""Integer swept AABB helpers for a foot-anchored 3D character."""
AXES=((1,'y'),(0,'x'),(2,'z'))

def bounds(pos,half,height):
    x,y,z=pos
    return (x-half,y,z-half),(x+half,y+height,z+half)

def overlaps(pos,half,height,boxes):
    lo,hi=bounds(pos,half,height)
    return any(all(lo[i]<b['hi'][i] and b['lo'][i]<hi[i] for i in range(3)) for b in boxes)

def sweep(pos,half,height,delta,boxes):
    result=list(pos)
    contacts={}
    for axis,name in AXES:
        step=delta[axis]
        if step==0:
            continue
        normal=-1 if step>0 else 1
        lo,hi=bounds(result,half,height)
        best=None
        for box in boxes:
            if not all(lo[i]<box['hi'][i] and box['lo'][i]<hi[i] for i in range(3) if i!=axis):
                continue
            gap=box['lo'][axis]-hi[axis] if step>0 else lo[axis]-box['hi'][axis]
            if 0<=gap<=abs(step):
                key=(gap,box['id'])
                if best is None or key<best[0]:
                    best=key,box
        if best is None:
            result[axis]+=step
        else:
            (gap,ident),box=best
            result[axis]-=normal*gap
            contacts[name]={'id':ident,'normal':normal,'velocity':list(box['velocity'])}
    return tuple(result),contacts
