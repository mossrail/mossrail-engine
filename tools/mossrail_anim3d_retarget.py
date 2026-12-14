"""Local retarget map and deterministic nearest-motion features."""
from fractions import Fraction
from mossrail_document import Fault
from mossrail_anim3d_blend import qmul,qinv,unit

def need(ok,msg):
    if not ok: raise Fault('MR_ANIM3D_RETARGET',msg)
def numeric(x):
    return type(x) in (int,float) and -1e9<=x<=1e9

def retarget(pose,source_rest,target_rest,mapping,scale_ratio):
    need(pose.keys()==source_rest.keys() and mapping.keys()==target_rest.keys() and
         all(isinstance(i,str) and i in source_rest for i in mapping.values()) and len(set(mapping.values()))==len(mapping),
         'Mapping must cover target bones with distinct known source bones.')
    need(numeric(scale_ratio) and 0<scale_ratio<=1000,'Invalid translation correction scale.')
    out={}
    for target,bind in target_rest.items():
        source=mapping[target];p,r=pose[source],source_rest[source]
        need(all(x>1e-9 for x in r['scale']),'Retarget bind scale is singular.')
        t=[a+(b-c)*scale_ratio for a,b,c in zip(bind['translation'],p['translation'],r['translation'])]
        s=[a*b/c for a,b,c in zip(bind['scale'],p['scale'],r['scale'])]
        need(all(numeric(x) for x in t+s) and all(x>1e-9 for x in s),'Retarget transform exceeds bounds.')
        q=unit(qmul(unit(bind['rotation']),qmul(qinv(unit(r['rotation'])),unit(p['rotation']))))
        out[target]={'translation':t,'rotation':q,'scale':s}
    return out

def match(profiles,desired):
    need(type(profiles) is dict and 1<=len(profiles)<=64 and type(desired) is list and 1<=len(desired)<=64
         and all(numeric(v) for v in desired),'Expected bounded desired feature vector and clip profiles.')
    matches=[]
    for name,data in profiles.items():
        need(type(name) is str and type(data) is list and len(data)==len(desired)
             and all(numeric(v) for v in data),'Invalid candidate motion feature vector.')
        matches.append((sum((Fraction(x)-Fraction(y))**2 for x,y in zip(data,desired)),name))
    return min(matches)[1]
