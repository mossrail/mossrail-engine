"""Deterministic numeric emitter states; no art generation."""
from hashlib import sha256

def pick(keys,stream,lo,hi):
    packet=':'+':'.join(str(x) for x in (*keys,stream))
    return lo+int.from_bytes(sha256(packet.encode('ascii')).digest()[:8],'big')%(hi-lo+1)

def spawn(seed,emitter,tick,serial,origin=None):
    keys=(seed,emitter['id'],tick,serial,'spawn')
    shape=emitter['shape'];lo,hi=shape['lo'],shape['hi'];kind=shape['kind']
    pos=list(lo) if kind=='point' else [pick(keys,f'pos{i}',lo[i],hi[i]) for i in range(3)]
    if kind=='surface' and all(lo[i]!=hi[i] for i in range(3)):
        face=pick(keys,'face',0,5)
        pos[face//2]=(lo if face%2==0 else hi)[face//2]
    if origin is not None:
        pos=[p+o for p,o in zip(pos,origin)]
    spread=emitter['spread']
    v=[x+pick(keys,f'vel{i}',-spread,spread) for i,x in enumerate(emitter['velocity'])]
    return {'id':serial,'emitter':emitter['id'],'pos':pos,'velocity':v,'age':0,'life':emitter['life'],'trail':[pos[:]]}

def acceleration(seed,emitter,particle,tick):
    keys=(seed,emitter['id'],tick,particle['id'],'acceleration')
    a=emitter['accel'];w=emitter['wind'];extent=emitter['turbulence']
    return tuple(x+y+pick(keys,f'axis{i}',-extent,extent) for i,(x,y) in enumerate(zip(a,w)))
